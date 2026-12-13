"""Lead sheet -> one event per slot where a melody note, a bass note or a chord starts.

Grid facts used here (01-interfaces §1, CONTEXT): slot 0 is ``beats[0]``, a downbeat; a beat falls
on every ``subdiv``-th slot; bar ``b`` covers slots ``[b, b+1) * beats_per_bar * subdiv``.
Ornaments are ignored until stage 6.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

import numpy as np

from tartal.listen.grid import slot_to_time, time_to_slot
from tartal.schema import LeadSheet


@dataclass(frozen=True)
class Event:
    slot: int
    dur_slots: int
    t_s: float  # onset time of the slot (from the beat grid)
    dt_s: float  # time to the next event (or to this event's end for the last one)
    melody_midi: int | None
    bass_midi: int | None
    chord_pcs: tuple[int, ...]
    root_pc: int | None
    bass_pc: int | None
    chord_conf: float
    section: str | None
    beat_pos: int | None  # beat in the bar (0 = downbeat); None between beats
    bar: int

    @property
    def bass_target_pc(self) -> int | None:
        """Pitch class the bass should play: detected bass, else chord bass/root."""
        if self.bass_midi is not None:
            return self.bass_midi % 12
        return self.bass_pc if self.bass_pc is not None else self.root_pc


def slots_to_times(slots: list[int], beats: list[float], subdiv: int) -> list[float]:
    """Vectorised ``listen.grid.slot_to_time`` (linear between beats, extrapolated outside)."""
    b = np.asarray(beats, dtype=np.float64)
    pos = np.asarray(slots, dtype=np.float64) / subdiv
    t = np.interp(pos, np.arange(len(b)), b)
    t = np.where(pos < 0, b[0] + pos * (b[1] - b[0]), t)
    t = np.where(pos > len(b) - 1, b[-1] + (pos - len(b) + 1) * (b[-1] - b[-2]), t)
    return [float(x) for x in t]


def bar_slots(ls: LeadSheet) -> int:
    return ls.meter.beats_per_bar * ls.grid.subdiv


def section_at(ls: LeadSheet, slot: int) -> str | None:
    for s in ls.sections:
        if s.start_slot <= slot < s.end_slot:
            return s.id
    return ls.sections[-1].id if ls.sections and slot >= ls.sections[-1].end_slot else None


def build_events(ls: LeadSheet) -> list[Event]:
    """Merge melody, bass and chord onsets on the slot grid, in slot order."""
    subdiv = ls.grid.subdiv
    beats = [b.t for b in ls.beats]
    if len(beats) < 2:
        raise ValueError("lead sheet needs at least 2 beats")

    melody = {n.slot: n for n in ls.melody.notes}  # monophonic, one per slot
    bass: dict[int, tuple[int, int]] = {}  # slot -> (midi, dur_slots)
    for b in ls.bass:
        if b.slot not in bass or b.midi < bass[b.slot][0]:
            end = max(b.slot + 1, time_to_slot(b.offset, beats, subdiv))
            bass[b.slot] = (b.midi, end - b.slot)
    chords = sorted(ls.chords, key=lambda c: c.slot)
    chord_starts = [c.slot for c in chords]
    starts = sorted({*melody, *bass, *(c.slot for c in chords if c.label != "N")})

    end_slot = max(
        [ls.grid.n_slots]
        + [n.slot + n.dur_slots for n in ls.melody.notes]
        + [s + d for s, (_, d) in bass.items()]
    )
    onset_t = slots_to_times([*starts, end_slot], beats, subdiv)
    events: list[Event] = []
    for i, slot in enumerate(starts):
        nxt = starts[i + 1] if i + 1 < len(starts) else end_slot
        own = []
        if slot in melody:
            own.append(melody[slot].dur_slots)
        if slot in bass:
            own.append(bass[slot][1])
        dur = max(1, min(nxt - slot, max(own))) if own else max(1, nxt - slot)

        k = bisect_right(chord_starts, slot) - 1
        chord = chords[k] if k >= 0 and slot < chords[k].slot + chords[k].dur_slots else None
        if chord is not None and chord.label == "N":
            chord = None

        t = onset_t[i]
        t_next = slot_to_time(slot + dur, beats, subdiv) if i + 1 == len(starts) else onset_t[i + 1]
        events.append(
            Event(
                slot=slot,
                dur_slots=dur,
                t_s=t,
                dt_s=max(t_next - t, 1e-3),
                melody_midi=melody[slot].midi if slot in melody else None,
                bass_midi=bass[slot][0] if slot in bass else None,
                chord_pcs=tuple(chord.pcs) if chord else (),
                root_pc=chord.root_pc if chord else None,
                bass_pc=chord.bass_pc if chord else None,
                chord_conf=chord.confidence if chord else 0.0,
                section=section_at(ls, slot),
                beat_pos=(slot // subdiv) % ls.meter.beats_per_bar if slot % subdiv == 0 else None,
                bar=slot // bar_slots(ls),
            )
        )
    return events
