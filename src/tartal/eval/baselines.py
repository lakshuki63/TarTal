"""The three baseline systems (paper systems 1-3). Each writes a normal Tab IR.

1. ``chords_only``: the standard open or barre shape of every detected chord, strummed once where
   the chord changes. No melody, no hand model, capo 0.
2. ``naive_tab``: transcribe-then-tab. Note events of a polyphonic transcription (Basic Pitch on
   the full mix, ``listen.fullmix``) are snapped to the grid; per onset the highest note and up to
   two below it each take the lowest fret on a free string. No search, no hand model, capo 0.
3. ``no_hand_model``: the full arranger with the hand span limit and the stretch cost counted in
   frets instead of millimetres (``FRET_SPAN`` frets for every player and neck position). The Fitts
   move cost is unchanged.

Systems 1 and 2 do not depend on the hand profile or the level: both are only recorded in the tab.
Their ``shape`` and ``summary`` fields are recomputed from the notes (``eval.metrics``); costs are
0. Pure: no I/O beyond the cached YAML configs.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import cache

import numpy as np
import numpy.typing as npt

from tartal.arrange.arranger import arrange
from tartal.arrange.events import bar_slots, bar_tempos, beat_tempos, section_at
from tartal.hand.fingering import Note, notes_from_frets
from tartal.hand.levels import LevelConfig, level_config
from tartal.hand.shapes import PlacedShape, expand_shapes, load_shapes
from tartal.listen.grid import time_to_slot
from tartal.schema import (
    ArrangeOptions,
    Bar,
    EventCost,
    HandProfile,
    LeadSheet,
    Shape,
    TabEvent,
    TabIR,
    TabNote,
    TabSummary,
)

from .difficulty import difficulty
from .metrics import (
    chord_coverage,
    chord_third,
    melody_note_accuracy,
    with_recomputed_shapes,
)

FRET_SPAN = 4  # highest - lowest fretted fret (system 3)
MAX_VOICES = 3  # naive: top note + up to 2 below
GUITAR_RANGE = (40, 88)  # MIDI: open low E .. fret 24 on the high E string
MAX_FRET = 24
_MAX_SHIFT = 12  # barre shapes up to one octave cover every root
_MIN_STRUM = 4  # open and barre shapes sound >= 4 strings; triads are not strummed

# Detected chord quality -> library quality, where the library has no shape of its own.
_LIBRARY_QUALITY = {
    "maj": "maj", "min": "min", "7": "7", "min7": "min7", "maj7": "maj7", "5": "5",
    "9": "7", "11": "7", "13": "7", "maj9": "maj7", "maj13": "maj7",
    "min9": "min7", "min11": "min7", "min13": "min7",
}  # fmt: skip


def library_quality(quality: str) -> str:
    """Library quality for a detected one: extensions drop to their seventh chord, anything else
    to the triad with the same third, chords without a third (sus) to a power chord."""
    if quality in _LIBRARY_QUALITY:
        return _LIBRARY_QUALITY[quality]
    third = chord_third(quality)
    return "5" if third is None else "min" if third == 3 else "maj"


@cache
def _strum_shapes() -> tuple[PlacedShape, ...]:
    shapes = [
        s
        for s in load_shapes()
        if s.quality == "5" or sum(f is not None for f in s.frets) >= _MIN_STRUM
    ]
    return tuple(expand_shapes(shapes, _MAX_SHIFT))


def standard_shape(root_pc: int, quality: str, tuning: Sequence[int]) -> tuple[str, list[Note]]:
    """(name, notes) of the lowest shape on the neck for this chord, its root on the root string.

    Lowest = smallest highest fret; then more strings, then the shape's name.
    """
    lib = library_quality(quality)
    fits = []
    for p in _strum_shapes():
        root_fret = p.shape.root_fret + p.shift
        if p.shape.quality == lib and (tuning[p.shape.root_string - 1] + root_fret) % 12 == root_pc:
            notes = list(notes_from_frets(p.frets))
            fits.append((max(f for _, f in notes), -len(notes), p.shape.name, notes))
    _, _, name, notes = min(fits)
    return name, notes


def _build(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    events: Iterable[tuple[int, int, str, Sequence[tuple[Note, str]]]],
    warnings: list[str],
) -> TabIR:
    """Tab IR (capo 0) from ``(slot, dur_slots, shape id, [(note, role)])`` in slot order."""
    events = list(events)
    per_bar = bar_slots(ls)
    n_bars = max([-(-ls.grid.n_slots // per_bar)] + [s // per_bar + 1 for s, *_ in events])
    tempos, beat_bpm = bar_tempos(ls, n_bars), beat_tempos(ls, n_bars)
    bars = [
        Bar(
            index=i,
            section=section_at(ls, i * per_bar),
            tempo_bpm=tempos[i],
            beat_tempos=beat_bpm[i],
        )
        for i in range(n_bars)
    ]
    tuning = profile.tuning
    for slot, dur, name, notes in events:
        bars[slot // per_bar].events.append(
            TabEvent(
                slot=slot,
                dur_slots=dur,
                notes=[
                    TabNote(string=s, fret=f, role=role, midi=tuning[s - 1] + f)
                    for (s, f), role in sorted(notes)
                ],
                shape=Shape(id=name, fingers=0, span_mm=0.0, position_fret=0),
                cost=EventCost(phys=0.0, music=0.0, move=0.0),
            )
        )
    tab = TabIR(
        leadsheet_sha=ls.audio.sha256,
        profile=profile,
        level=level,
        capo=0,
        tuning=list(tuning),
        tempo_bpm=ls.tempo_bpm,
        start_s=round(ls.beats[0].t, 4),
        time_sig=(ls.meter.beats_per_bar, 4),
        subdiv=ls.grid.subdiv,
        bars=bars,
        summary=TabSummary(
            total_cost=0.0,
            max_span_mm=0.0,
            fast_moves=0,
            melody_coverage=0.0,
            chord_coverage=0.0,
            difficulty=0.0,
        ),
        warnings=warnings,
    )
    tab = with_recomputed_shapes(tab)
    # nan (no melody / no chord in the lead sheet) is not valid JSON: 0, as the arranger writes
    tab.summary.melody_coverage = float(np.nan_to_num(melody_note_accuracy(tab, ls)["note_chroma"]))
    tab.summary.chord_coverage = float(np.nan_to_num(chord_coverage(tab, ls)))
    tab.summary.difficulty = round(difficulty(tab), 4)
    return tab


def chords_only(ls: LeadSheet, profile: HandProfile, level: int) -> TabIR:
    """System 1: one strum per chord change; the chord rings until the next change or ``N``."""
    spans: list[tuple[int, int, str, int, str]] = []  # slot, end, label, root, quality
    for c in sorted(ls.chords, key=lambda c: c.slot):
        if c.label == "N" or c.root_pc is None:
            continue
        end = c.slot + c.dur_slots
        if spans and spans[-1][2] == c.label and spans[-1][1] == c.slot:
            spans[-1] = (*spans[-1][:1], end, *spans[-1][2:])
        else:
            spans.append((c.slot, end, c.label, c.root_pc, c.quality))
    events = []
    swapped: set[str] = set()
    for slot, end, label, root, quality in spans:
        name, notes = standard_shape(root, quality, profile.tuning)
        if library_quality(quality) != quality:
            swapped.add(label)
        low = max(notes)[0]  # the lowest string carries the bass
        roles = [(n, "bass" if n[0] == low else "harmony") for n in notes]
        events.append((slot, end - slot, name, roles))
    warnings = [] if events else ["no chords detected: the chords-only tab is empty"]
    if swapped:
        warnings.append(f"no library shape, simplified: {', '.join(sorted(swapped))}")
    return _build(ls, profile, level, events, warnings)


def lowest_frets(midis: Sequence[int], tuning: Sequence[int]) -> list[Note]:
    """Each pitch, highest first, on the free string where its fret is lowest (else left out)."""
    out: list[Note] = []
    for m in sorted(midis, reverse=True):
        used = {s for s, _ in out}
        options = [
            (m - open_midi, s)
            for s, open_midi in enumerate(tuning, 1)
            if s not in used and 0 <= m - open_midi <= MAX_FRET
        ]
        if options:
            fret, string = min(options)
            out.append((string, fret))
    return out


def naive_tab(
    notes: npt.NDArray[np.float64], ls: LeadSheet, profile: HandProfile, level: int = 1
) -> TabIR:
    """System 2. ``notes``: (N, 4) onset s, offset s, MIDI, amplitude of the full mix."""
    beats, subdiv = [b.t for b in ls.beats], ls.grid.subdiv
    by_slot: dict[int, dict[int, int]] = {}  # slot -> {midi: end slot}
    arr = np.asarray(notes, dtype=np.float64).reshape(-1, 4)
    lo, hi = GUITAR_RANGE
    arr = arr[(arr[:, 2] >= lo) & (arr[:, 2] <= hi)]
    if len(arr):
        starts = np.asarray(time_to_slot(arr[:, 0], beats, subdiv))
        ends = np.asarray(time_to_slot(arr[:, 1], beats, subdiv))
        for s, e, m in zip(starts.tolist(), ends.tolist(), arr[:, 2].tolist(), strict=True):
            if s >= 0:
                here = by_slot.setdefault(int(s), {})
                here[round(m)] = max(here.get(round(m), 0), int(e))
    slots = sorted(by_slot)
    events = []
    for i, slot in enumerate(slots):
        top = sorted(by_slot[slot], reverse=True)[:MAX_VOICES]
        placed = lowest_frets(top, profile.tuning)
        dur = max(1, by_slot[slot][top[0]] - slot)
        if i + 1 < len(slots):
            dur = min(dur, slots[i + 1] - slot)
        roles = [(n, "melody" if k == 0 else "harmony") for k, n in enumerate(placed)]
        events.append((slot, dur, "naive", roles))
    warnings = [] if events else ["no transcribed notes in the guitar's range: the tab is empty"]
    return _build(ls, profile, level, events, warnings)


def fret_span_config(level: int) -> LevelConfig:
    """The level's preset with the span counted in frets (system 3)."""
    return level_config(level).model_copy(update={"max_fret_span": FRET_SPAN})


def no_hand_model(
    ls: LeadSheet, profile: HandProfile, level: int, options: ArrangeOptions | None = None
) -> TabIR:
    """System 3: same arranger and capo search, reach in frets instead of millimetres."""
    return arrange(ls, profile, level, options, fret_span_config(level))
