"""Per-event candidates: melody position x texture accompaniment, filtered by the hand model.

Melody: every (string, fret) on the level's ``melody_strings`` with ``tuning[s] + capo + fret ==
midi`` and fret <= ``max_fret``; if there is none, the same note an octave up or down (cost
``w.melody_octave``). Accompaniment: whatever the texture offers for this event
(``textures.accompaniment``: bass, fills, chord voicings). Every candidate passes
``hand.rules.check``; if nothing survives, one empty "rest/hold" candidate keeps the path unbroken.

Extra music costs on top of ``c_music``: ``w.melody_octave`` for an octave-moved melody,
``w.missing_bass`` for no bass where the texture wants one (downbeats; every allowed beat with an
alternating bass; twice that on sam), ``w.fill`` for a fill event left empty.

Raga filter (stage 6): with ``allowed_pcs`` (the lead sheet's raga pitch set) accompaniment notes
outside the set are not offered; the melody is never filtered.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from tartal.hand.costs import EventContext, c_music, c_phys
from tartal.hand.fingering import Note, finger
from tartal.hand.geometry import event_span_mm
from tartal.hand.levels import LevelConfig, TextureSpec, texture_spec
from tartal.hand.rules import check
from tartal.hand.shapes import Voicing
from tartal.schema import HandProfile

from .events import Event
from .textures import accompaniment

K_MAX = 150
ALL_STRINGS = (1, 2, 3, 4, 5, 6)


@dataclass(frozen=True)
class Candidate:
    notes: tuple[Note, ...]  # (string, fret_rel), sorted by string
    melody: Note | None
    bass: Note | None
    octave_shift: int  # 0, +12 or -12 semitones applied to the melody
    fingers: int
    barre_abs: int | None
    position: int | None  # abs fret of the index finger; None if no fretted note
    top_fret: int | None  # highest fretted abs fret; None if no fretted note
    span_mm: float
    c_phys: float  # unweighted (the arranger applies w.phys)
    c_music: float  # weighted music cost incl. octave, missing-bass and fill extras
    local: float  # w.phys * c_phys + c_music
    harmony: tuple[Note, ...] = ()  # fills / voicing notes (not melody, not bass)
    voicing: str | None = None  # shape-library name if the accompaniment is a voicing

    @property
    def is_rest(self) -> bool:
        return not self.notes


def melody_positions(
    midi: int,
    tuning: Sequence[int],
    capo: int,
    max_fret: int,
    strings: Sequence[int] = ALL_STRINGS,
) -> list[Note]:
    """All (string, fret_rel) on ``strings`` that sound ``midi``."""
    out = []
    for s in sorted(strings):
        f = midi - tuning[s - 1] - capo
        if 0 <= f <= max_fret:
            out.append((s, f))
    return out


def wants_bass(ev: Event, spec: TextureSpec, cfg: LevelConfig) -> bool:
    """True if leaving out the bass here costs ``w.missing_bass``."""
    if spec.bass == "none" or ev.bass_target_pc is None or not cfg.bass_allowed(ev.beat_pos):
        return False
    if spec.bass == "open" and ev.bass_target_pc not in ev.chord_pcs:
        return False
    return ev.beat_pos == 0 or spec.alt_bass


def candidates(
    ev: Event,
    profile: HandProfile,
    level_cfg: LevelConfig,
    capo: int,
    texture: str,
    chord_voicings: dict[int, Sequence[Voicing]] | None = None,
    allowed_pcs: frozenset[int] | None = None,
) -> list[Candidate]:
    """Rule-valid candidates for one event, cheapest first (ties broken by notes), at most K_MAX.

    ``chord_voicings`` maps a melody MIDI pitch to its voicings (``hand.shapes.voicings``) for the
    event's chord; leave it out for textures without voicings.
    """
    spec = texture_spec(texture)
    tuning = tuple(profile.tuning)
    w = level_cfg.w
    strings = level_cfg.melody_strings
    melody_opts: list[tuple[Note | None, int]] = [(None, 0)]
    if ev.melody_midi is not None:
        exact = melody_positions(ev.melody_midi, tuning, capo, level_cfg.max_fret, strings)
        melody_opts = [(n, 0) for n in exact]
        if not exact:
            for shift in (12, -12):
                pos = melody_positions(
                    ev.melody_midi + shift, tuning, capo, level_cfg.max_fret, strings
                )
                melody_opts += [(n, shift) for n in pos]

    bass_wanted = wants_bass(ev, spec, level_cfg)
    # c_music's "right bass" check: the fifth on alternating-bass beats; none on fill events
    fill = ev.kind == "fill"
    ctx_base = dict(
        tuning=tuning,
        capo=capo,
        chord_pcs=ev.chord_pcs,
        root_pc=None if fill else ev.root_pc,
        bass_midi=None if fill else (ev.bass_target_pc if ev.alt_fifth else ev.bass_midi),
    )
    out: list[Candidate] = []
    seen: set[tuple[Note, ...]] = set()
    for mel, shift in melody_opts:
        mel_midi = None if ev.melody_midi is None else ev.melody_midi + shift
        voic = (chord_voicings or {}).get(mel_midi, ()) if mel_midi is not None else ()
        for acc in accompaniment(ev, spec, level_cfg, tuning, capo, mel, mel_midi, voic):
            if allowed_pcs is not None and any(
                (tuning[s - 1] + capo + f) % 12 not in allowed_pcs for s, f in acc.notes
            ):
                continue
            notes = tuple(sorted(n for n in (mel, *acc.notes) if n is not None))
            if not notes or notes in seen or check(notes, capo, profile, level_cfg, melody=mel):
                continue
            seen.add(notes)
            ctx = EventContext(melody_midi=mel_midi, **ctx_base)  # type: ignore[arg-type]
            music = c_music(notes, ctx, level_cfg)
            music += w.melody_octave * (shift != 0)
            music += w.missing_bass * (1 + ev.sam) * (bass_wanted and acc.bass is None)
            music += w.fill * (ev.kind == "fill" and not acc.harmony)
            phys = c_phys(notes, capo, profile, level_cfg)
            fing = finger(notes, capo)
            out.append(
                Candidate(
                    notes=notes,
                    melody=mel,
                    bass=acc.bass,
                    octave_shift=shift,
                    fingers=fing.fingers,
                    barre_abs=fing.barre[0] if fing.barre else None,
                    position=fing.position,
                    top_fret=max((capo + f for _, f in notes if f > 0), default=None),
                    span_mm=event_span_mm(notes, capo, profile.scale_length_mm),
                    c_phys=phys,
                    c_music=music,
                    local=w.phys * phys + music,
                    harmony=acc.harmony,
                    voicing=acc.voicing,
                )
            )
    if ev.melody_midi is None or not out:
        out.append(rest_candidate(ev, level_cfg, texture))  # accompaniment may stay silent
    out.sort(key=lambda c: (c.local, c.notes))
    return out[:K_MAX]


def rest_candidate(ev: Event, level_cfg: LevelConfig, texture: str = "melody_bass_13") -> Candidate:
    """Empty event: costs a missing melody, a wanted bass and a fill, so it is a last resort."""
    w = level_cfg.w
    music = w.melody * (ev.melody_midi is not None)
    music += w.missing_bass * (1 + ev.sam) * wants_bass(ev, texture_spec(texture), level_cfg)
    music += w.fill * (ev.kind == "fill")
    return Candidate(
        notes=(),
        melody=None,
        bass=None,
        octave_shift=0,
        fingers=0,
        barre_abs=None,
        position=None,
        top_fret=None,
        span_mm=0.0,
        c_phys=0.0,
        c_music=music,
        local=music,
    )
