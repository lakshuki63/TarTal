"""Textures: what the arranger may add around the melody (stage 5).

A texture never changes the algorithm (same events -> candidates -> Viterbi, same cost function);
it only changes which accompaniment options each event offers, and adds accompaniment-only events.
Texture definitions live in ``configs/levels.yaml`` (``textures:``), read as ``TextureSpec``:

- ``melody_open_bass`` (L1): open E/A/D bass on allowed beats (beat 1), only if it is a chord tone.
- ``melody_bass_13`` (L2): bass (strings 4-6, any fret in range) on beats 1 and 3.
- ``arpeggio`` (L3): bass on beats 1 and 3, 1-2 chord tones (strings 2-4) on free 8ths between
  melody notes, small voicings (<= 3 notes) under the melody.
- ``fingerstyle_alt_bass`` (L4): alternating root-fifth bass on every beat, shape-library voicings
  under the melody (barres allowed by the level).
- ``fingerstyle_full`` (L5): L4 + the fills on held notes.

Indian (stage 6): no texture event is added under a sliding note (the slide needs the hand) or
inside a drone region (the drone Sa on the downbeats is the accompaniment there), and drone events
get no fills or chord voicings: only the bass (Sa, or Pa as the alternating fifth).

Pure: no I/O beyond the cached YAML config.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from tartal.hand.fingering import Note
from tartal.hand.levels import LevelConfig, TextureSpec
from tartal.hand.shapes import Voicing
from tartal.schema import LeadSheet

from .events import Event, chord_at, is_indian, retime

TEXTURES: tuple[str, ...] = (
    "melody",
    "melody_open_bass",
    "melody_bass_13",
    "arpeggio",
    "fingerstyle_alt_bass",
    "fingerstyle_full",
)
BASS_STRINGS = (4, 5, 6)  # bass notes go on D, A, low E
FILL_STRINGS = (2, 3, 4)  # p-i-m: fills on B, G, D


@dataclass(frozen=True)
class Accompaniment:
    """Notes played with (or, in a fill event, instead of) the melody."""

    bass: Note | None
    harmony: tuple[Note, ...] = ()
    voicing: str | None = None  # shape name when taken from the shape library

    @property
    def notes(self) -> tuple[Note, ...]:
        return tuple(n for n in (self.bass, *self.harmony) if n is not None)


def _pitch(note: Note, tuning: Sequence[int], capo: int) -> int:
    return tuning[note[0] - 1] + capo + note[1]


def expand_events(
    events: Sequence[Event],
    ls: LeadSheet,
    spec: TextureSpec,
    cfg: LevelConfig,
    indian: bool = True,
) -> list[Event]:
    """Add the texture's accompaniment-only events and mark alternating-bass beats.

    Fill events go on free 8th slots while a chord sounds, between the first and the last event;
    alternating-bass events go on every allowed beat without an event. Every new event carries the
    melody pitch sounding there (or the last one played) as ``held_midi``.
    """
    if not events or not (spec.fills or spec.alt_bass):
        return list(events)
    subdiv = ls.grid.subdiv
    bpb = ls.meter.beats_per_bar
    eighth = max(1, subdiv // 2)
    taken = {e.slot for e in events}
    first, last = events[0].slot, events[-1].slot + events[-1].dur_slots
    by_slot = sorted(events, key=lambda e: e.slot)
    regions = [(r.start_slot, r.end_slot) for r in ls.drone] if indian and is_indian(ls) else []
    sliding = [
        (e.slot, e.melody_end or e.slot + e.dur_slots)
        for e in events
        if e.ornament is not None and e.ornament[0] == "slide"
    ]

    new: list[Event] = []
    held: int | None = None
    held_end = -1
    k = 0
    for slot in range(first - first % eighth, last, eighth):
        while k < len(by_slot) and by_slot[k].slot <= slot:
            e = by_slot[k]
            if e.melody_midi is not None:
                held, held_end = e.melody_midi, e.melody_end or e.slot + e.dur_slots
            k += 1
        if slot in taken or slot < first:
            continue
        if any(a <= slot < b for a, b in regions) or any(a < slot < b for a, b in sliding):
            continue
        on_beat = slot % subdiv == 0
        beat_pos = (slot // subdiv) % bpb if on_beat else None
        kind: str | None = None
        if spec.alt_bass and on_beat and cfg.bass_allowed(beat_pos):
            kind = "beat"
        elif spec.fills:
            kind = "fill"
        if kind is None:
            continue
        chord = chord_at(ls, slot)
        if chord is None:
            continue
        sounding = held if held_end > slot else None
        new.append(
            Event(
                slot=slot,
                dur_slots=eighth,
                t_s=0.0,  # set by retime
                dt_s=1e-3,
                melody_midi=None,
                bass_midi=None,
                chord_pcs=tuple(chord.pcs),  # type: ignore[attr-defined]
                root_pc=chord.root_pc,  # type: ignore[attr-defined]
                bass_pc=chord.bass_pc,  # type: ignore[attr-defined]
                chord_conf=chord.confidence,  # type: ignore[attr-defined]
                section=by_slot[max(k - 1, 0)].section,
                beat_pos=beat_pos,
                bar=slot // (bpb * subdiv),
                kind="beat" if kind == "beat" else "fill",
                held_midi=sounding if sounding is not None else held,
            )
        )
    merged = sorted([*events, *new], key=lambda e: e.slot)
    if spec.alt_bass:
        merged = [
            replace(e, alt_fifth=True) if e.beat_pos is not None and e.beat_pos % 2 == 1 else e
            for e in merged
        ]
    # the last event keeps its own duration; the new ones get theirs from the next event
    return retime(merged, ls)


def _bass_notes(
    ev: Event,
    spec: TextureSpec,
    cfg: LevelConfig,
    tuning: Sequence[int],
    capo: int,
    melody: Note | None,
    top: int | None,
) -> list[Note]:
    target = ev.bass_target_pc
    if spec.bass == "none" or target is None or not cfg.bass_allowed(ev.beat_pos):
        return []
    if spec.bass == "open" and target not in ev.chord_pcs:
        return []  # level 1: open bass only when it is a chord tone
    first = max(BASS_STRINGS[0], melody[0] + 1 if melody else 1)
    max_f = 0 if spec.bass == "open" else cfg.max_fret
    out = []
    for s in range(first, len(tuning) + 1):
        for f in range(max_f + 1):
            p = tuning[s - 1] + capo + f
            if p % 12 == target and (top is None or p < top):
                out.append((s, f))
    return out


def _fill_sets(
    ev: Event, spec: TextureSpec, cfg: LevelConfig, tuning: Sequence[int], capo: int
) -> list[tuple[Note, ...]]:
    """1..spec.fills chord tones on the fill strings, under the held melody, on distinct strings."""
    top = ev.top_midi
    notes = [
        (s, f)
        for s in FILL_STRINGS
        for f in range(cfg.max_fret + 1)
        if (tuning[s - 1] + capo + f) % 12 in ev.chord_pcs
        and (top is None or tuning[s - 1] + capo + f < top)
    ]
    sets: list[tuple[Note, ...]] = []
    for n in range(1, spec.fills + 1):
        for combo in combinations(notes, n):
            if len({s for s, _ in combo}) == n:
                sets.append(tuple(sorted(combo)))
    return sets


def accompaniment(
    ev: Event,
    spec: TextureSpec,
    cfg: LevelConfig,
    tuning: Sequence[int],
    capo: int,
    melody: Note | None,
    mel_midi: int | None,
    chord_voicings: Sequence[Voicing] = (),
) -> list[Accompaniment]:
    """Accompaniment options to combine with one melody position (always includes "nothing").

    ``chord_voicings`` are the shape-library voicings of the event's chord with this melody note
    on top (``hand.shapes.voicings``); only those using this melody position are taken, and only
    on beats where the level allows a bass.
    """
    top = mel_midi if mel_midi is not None else ev.top_midi
    opts: list[Accompaniment] = [Accompaniment(None)]
    basses = _bass_notes(ev, spec, cfg, tuning, capo, melody, top)
    opts += [Accompaniment(b) for b in basses]

    if ev.drone:  # drone: the bass (Sa / Pa) only
        return opts
    if ev.kind == "fill" and spec.fills:
        for fill in _fill_sets(ev, spec, cfg, tuning, capo):
            opts.append(Accompaniment(None, fill))
    elif ev.kind == "beat" and spec.fills and ev.melody_midi is None:
        # a beat in a held note: bass plus fills (fingerstyle_full)
        for b in basses:
            bp = _pitch(b, tuning, capo)
            for fill in _fill_sets(ev, spec, cfg, tuning, capo):
                if all(n[0] < b[0] and _pitch(n, tuning, capo) > bp for n in fill):
                    opts.append(Accompaniment(b, fill))

    if spec.voicing_notes and melody is not None and cfg.bass_allowed(ev.beat_pos):
        for v in chord_voicings:
            if v.melody != melody or len(v.notes) > spec.voicing_notes:
                continue
            rest = [n for n in v.notes if n != melody]
            if not rest:
                continue
            low = min(rest, key=lambda n: _pitch(n, tuning, capo))
            bass = low if low[0] in BASS_STRINGS else None
            harmony = tuple(sorted(n for n in rest if n != bass))
            opts.append(Accompaniment(bass, harmony, v.name))
    return opts
