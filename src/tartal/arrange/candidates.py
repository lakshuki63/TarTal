"""Per-event candidates for melody + optional bass, filtered by the hand model.

Melody: every (string, fret) with ``tuning[s] + capo + fret == midi`` and fret <= ``max_fret``; if
there is none, the same note an octave up or down (cost ``w.melody_octave``). Bass: none, or the
detected bass / chord bass pitch class on strings 4-6, below the melody string and lower in pitch,
only on beat positions the level allows (``bass_beats``). Texture ``melody`` never adds a bass,
``melody_open_bass`` only uses open bass strings. Every candidate passes ``hand.rules.check``.
If nothing survives, one empty "rest/hold" candidate keeps the path unbroken.
"""

from __future__ import annotations

from dataclasses import dataclass

from tartal.hand.costs import EventContext, c_music, c_phys
from tartal.hand.fingering import Note, finger
from tartal.hand.geometry import event_span_mm
from tartal.hand.levels import LevelConfig
from tartal.hand.rules import check
from tartal.schema import HandProfile

from .events import Event

K_MAX = 150
MELODY_ONLY = frozenset({"melody"})
OPEN_BASS_ONLY = frozenset({"melody_open_bass"})
LOWEST_BASS_STRING = 4  # bass notes go on strings 4-6 (D, A, low E)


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
    c_music: float  # weighted music cost incl. octave and missing-bass extras
    local: float  # w.phys * c_phys + c_music

    @property
    def is_rest(self) -> bool:
        return not self.notes


def melody_positions(midi: int, tuning: tuple[int, ...], capo: int, max_fret: int) -> list[Note]:
    """All (string, fret_rel) that sound ``midi``, strings 1..6."""
    out = []
    for s, open_midi in enumerate(tuning, start=1):
        f = midi - open_midi - capo
        if 0 <= f <= max_fret:
            out.append((s, f))
    return out


def _bass_options(
    ev: Event,
    melody: Note | None,
    mel_midi: int | None,
    tuning: tuple[int, ...],
    capo: int,
    max_fret: int,
    open_only: bool,
) -> list[Note]:
    target = ev.bass_target_pc
    if target is None:
        return []
    first = max(LOWEST_BASS_STRING, (melody[0] + 1) if melody else 1)
    out = []
    for s in range(first, len(tuning) + 1):
        for f in range(0, (0 if open_only else max_fret) + 1):
            p = tuning[s - 1] + capo + f
            if p % 12 == target and (mel_midi is None or p < mel_midi):
                out.append((s, f))
    return out


def candidates(
    ev: Event, profile: HandProfile, level_cfg: LevelConfig, capo: int, texture: str
) -> list[Candidate]:
    """Rule-valid candidates for one event, cheapest first (ties broken by notes), at most K_MAX."""
    tuning = tuple(profile.tuning)
    w = level_cfg.w
    melody_opts: list[tuple[Note | None, int]] = [(None, 0)]
    if ev.melody_midi is not None:
        exact = melody_positions(ev.melody_midi, tuning, capo, level_cfg.max_fret)
        melody_opts = [(n, 0) for n in exact]
        if not exact:
            for shift in (12, -12):
                pos = melody_positions(ev.melody_midi + shift, tuning, capo, level_cfg.max_fret)
                melody_opts += [(n, shift) for n in pos]

    bass_ok = texture not in MELODY_ONLY and level_cfg.bass_allowed(ev.beat_pos)
    wants_bass = bass_ok and ev.bass_target_pc is not None and ev.beat_pos == 0
    out: list[Candidate] = []
    for mel, shift in melody_opts:
        mel_midi = None if ev.melody_midi is None else ev.melody_midi + shift
        basses: list[Note | None] = [None]
        if bass_ok:
            basses += _bass_options(
                ev, mel, mel_midi, tuning, capo, level_cfg.max_fret, texture in OPEN_BASS_ONLY
            )
        for bass in basses:
            notes = tuple(sorted(n for n in (mel, bass) if n is not None))
            if not notes or check(notes, capo, profile, level_cfg, melody=mel):
                continue
            ctx = EventContext(
                tuning=tuning,
                capo=capo,
                melody_midi=mel_midi,
                chord_pcs=ev.chord_pcs,
                root_pc=ev.root_pc,
                bass_midi=ev.bass_midi,
            )
            music = c_music(notes, ctx, level_cfg)
            music += w.melody_octave * (shift != 0)
            music += w.missing_bass * (wants_bass and bass is None)
            phys = c_phys(notes, capo, profile, level_cfg)
            fing = finger(notes, capo)
            out.append(
                Candidate(
                    notes=notes,
                    melody=mel,
                    bass=bass,
                    octave_shift=shift,
                    fingers=fing.fingers,
                    barre_abs=fing.barre[0] if fing.barre else None,
                    position=fing.position,
                    top_fret=max((capo + f for _, f in notes if f > 0), default=None),
                    span_mm=event_span_mm(notes, capo, profile.scale_length_mm),
                    c_phys=phys,
                    c_music=music,
                    local=w.phys * phys + music,
                )
            )
    if ev.melody_midi is None or not out:
        out.append(rest_candidate(ev, level_cfg))  # bass-only events may also stay silent
    out.sort(key=lambda c: (c.local, c.notes))
    return out[:K_MAX]


def rest_candidate(ev: Event, level_cfg: LevelConfig) -> Candidate:
    """Empty event: costs a missing melody (and a missing downbeat bass) so it is a last resort."""
    w = level_cfg.w
    music = w.melody * (ev.melody_midi is not None)
    music += w.missing_bass * (
        level_cfg.bass_allowed(ev.beat_pos) and ev.beat_pos == 0 and ev.bass_target_pc is not None
    )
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
