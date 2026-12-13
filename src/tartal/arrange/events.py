"""Lead sheet -> one event per slot where a melody note, a bass note or a chord starts.

Grid facts used here (01-interfaces §1, CONTEXT): slot 0 is ``beats[0]``, a downbeat; a beat falls
on every ``subdiv``-th slot; bar ``b`` covers slots ``[b, b+1) * beats_per_bar * subdiv``.
Ornaments are ignored until stage 6.

``min_note_s`` (levels 1-2): a melody or bass note starting less than that many seconds after the
previous kept note is merged into it (the longer of the two keeps its pitch). Kept notes keep their
own slot and no rest is filled, so the tab keeps the song's rhythm and pauses.
Texture events (fills, alternating bass) are added later by ``textures.expand_events``.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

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
    kind: Literal["main", "fill", "beat"] = "main"  # main = from the lead sheet; others: textures
    melody_end: int | None = None  # end slot of this event's melody note (it may ring past dur)
    held_midi: int | None = None  # fill/beat events: melody pitch sounding (or last played)
    alt_fifth: bool = False  # alternating bass: play the chord's fifth instead of the root

    @property
    def bass_target_pc(self) -> int | None:
        """Pitch class the bass should play: detected bass, else chord bass/root (alternating
        bass: the chord's fifth on odd beats when the chord has one)."""
        if self.alt_fifth and self.root_pc is not None:
            fifth = (self.root_pc + 7) % 12
            if fifth in self.chord_pcs:
                return fifth
        if self.bass_midi is not None:
            return self.bass_midi % 12
        return self.bass_pc if self.bass_pc is not None else self.root_pc

    @property
    def top_midi(self) -> int | None:
        """Highest pitch the accompaniment must stay under: melody here, else the held one."""
        return self.melody_midi if self.melody_midi is not None else self.held_midi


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


def bar_tempos(ls: LeadSheet, n_bars: int) -> list[float]:
    """Each bar's tempo (bpm) from its real duration on the beat grid (the song's tempo map).

    Bar ``b`` spans beats ``[b * bpb, (b + 1) * bpb]``; a bar past the last beat keeps the last
    known tempo (or ``ls.tempo_bpm``). Rounded to 0.01 bpm (< 0.1 ms per bar).
    """
    bpb = ls.meter.beats_per_bar
    t = [b.t for b in ls.beats]
    out: list[float] = []
    last = ls.tempo_bpm
    for b in range(n_bars):
        i, j = b * bpb, (b + 1) * bpb
        if j < len(t) and t[j] > t[i]:
            last = round(bpb * 60.0 / (t[j] - t[i]), 2)
        elif i + 1 < len(t) and t[-1] > t[i]:  # partial last bar: mean beat period of what exists
            last = round((len(t) - 1 - i) * 60.0 / (t[-1] - t[i]), 2)
        out.append(last)
    return out


def beat_tempos(ls: LeadSheet, n_bars: int) -> list[list[float]]:
    """Each beat's tempo (bpm) from its real duration on the beat grid, grouped by bar.

    Beats past the last detected beat keep the last known tempo (or ``ls.tempo_bpm``). Rounded to
    0.01 bpm (< 0.1 ms per beat).
    """
    bpb = ls.meter.beats_per_bar
    t = [b.t for b in ls.beats]
    last = ls.tempo_bpm
    out: list[list[float]] = []
    for b in range(n_bars):
        bar = []
        for i in range(b * bpb, (b + 1) * bpb):
            if i + 1 < len(t) and t[i + 1] > t[i]:
                last = round(60.0 / (t[i + 1] - t[i]), 2)
            bar.append(last)
        out.append(bar)
    return out


def section_at(ls: LeadSheet, slot: int) -> str | None:
    for s in ls.sections:
        if s.start_slot <= slot < s.end_slot:
            return s.id
    return ls.sections[-1].id if ls.sections and slot >= ls.sections[-1].end_slot else None


def merge_short_notes(
    notes: Sequence[tuple[int, int, int]],
    slot_time: Sequence[float] | None = None,
    min_s: float = 0.0,
) -> list[tuple[int, int, int]]:
    """(slot, dur, midi) sorted by slot -> no two onsets closer than ``min_s`` seconds.

    ``slot_time[k]`` is the time (s) of slot ``k`` on the beat grid. A note starting too soon after
    the previous kept note is merged: if the previous note still sounds (legato), it is extended to
    the end of this one and the longer of the two keeps its pitch; if there is a rest between them,
    the longer note stays (at its own slot) and the shorter one is dropped. No kept onset moves and
    no rest is filled.
    """
    if min_s <= 0 or not notes or slot_time is None:
        return list(notes)
    out: list[list[int]] = []
    for slot, dur, midi in notes:
        if out:
            ps, pd, pm = out[-1]
            if slot_time[slot] - slot_time[ps] < min_s - 1e-9:
                if ps + pd >= slot:  # legato: one longer note
                    out[-1] = [ps, max(ps + pd, slot + dur) - ps, midi if dur > pd else pm]
                elif dur > pd:  # rest between: keep the longer note where it is
                    out[-1] = [slot, dur, midi]
                continue
        out.append([slot, dur, midi])
    return [(s, d, m) for s, d, m in out]


def chord_at(ls: LeadSheet, slot: int) -> object | None:
    """The (non-``N``) chord span sounding at ``slot``, or None."""
    for c in ls.chords:
        if c.slot <= slot < c.slot + c.dur_slots:
            return None if c.label == "N" else c
    return None


def build_events(ls: LeadSheet, min_note_s: float = 0.0) -> list[Event]:
    """Merge melody, bass and chord onsets on the slot grid, in slot order."""
    subdiv = ls.grid.subdiv
    beats = [b.t for b in ls.beats]
    if len(beats) < 2:
        raise ValueError("lead sheet needs at least 2 beats")

    last_slot = max(
        [ls.grid.n_slots]
        + [n.slot + n.dur_slots for n in ls.melody.notes]
        + [time_to_slot(b.offset, beats, subdiv) for b in ls.bass]
    )
    grid_t = slots_to_times(list(range(last_slot + 2)), beats, subdiv) if min_note_s > 0 else None
    mel_notes = merge_short_notes(
        [(n.slot, n.dur_slots, n.midi) for n in ls.melody.notes], grid_t, min_note_s
    )
    melody = {s: (m, d) for s, d, m in mel_notes}  # slot -> (midi, dur); monophonic
    raw_bass: dict[int, tuple[int, int]] = {}  # slot -> (midi, dur_slots)
    for b in ls.bass:
        if b.slot not in raw_bass or b.midi < raw_bass[b.slot][0]:
            end = max(b.slot + 1, time_to_slot(b.offset, beats, subdiv))
            raw_bass[b.slot] = (b.midi, end - b.slot)
    bass = {
        s: (m, d)
        for s, d, m in merge_short_notes(
            [(s, d, m) for s, (m, d) in sorted(raw_bass.items())], grid_t, min_note_s
        )
    }
    chords = sorted(ls.chords, key=lambda c: c.slot)
    chord_starts = [c.slot for c in chords]
    starts = sorted({*melody, *bass, *(c.slot for c in chords if c.label != "N")})

    end_slot = max(
        [ls.grid.n_slots]
        + [s + d for s, (_, d) in melody.items()]
        + [s + d for s, (_, d) in bass.items()]
    )
    onset_t = slots_to_times([*starts, end_slot], beats, subdiv)
    events: list[Event] = []
    for i, slot in enumerate(starts):
        nxt = starts[i + 1] if i + 1 < len(starts) else end_slot
        # the melody note sets the event's length (a longer bass must not fill the melody's pause);
        # bass-only events last as long as the bass note, chord-only ones until the next event
        if slot in melody:
            own = melody[slot][1]
        elif slot in bass:
            own = bass[slot][1]
        else:
            own = nxt - slot
        dur = max(1, min(nxt - slot, own))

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
                melody_midi=melody[slot][0] if slot in melody else None,
                bass_midi=bass[slot][0] if slot in bass else None,
                chord_pcs=tuple(chord.pcs) if chord else (),
                root_pc=chord.root_pc if chord else None,
                bass_pc=chord.bass_pc if chord else None,
                chord_conf=chord.confidence if chord else 0.0,
                section=section_at(ls, slot),
                beat_pos=(slot // subdiv) % ls.meter.beats_per_bar if slot % subdiv == 0 else None,
                bar=slot // bar_slots(ls),
                melody_end=slot + melody[slot][1] if slot in melody else None,
            )
        )
    return events


def retime(events: Sequence[Event], ls: LeadSheet) -> list[Event]:
    """After inserting events: cut each event at the next one and recompute ``dt_s``."""
    if not events:
        return []
    beats = [b.t for b in ls.beats]
    times = slots_to_times([e.slot for e in events], beats, ls.grid.subdiv)
    out = []
    for i, e in enumerate(events):
        if i + 1 < len(events):
            nxt = events[i + 1].slot
            e = replace(
                e,
                t_s=times[i],
                dur_slots=max(1, min(e.dur_slots, nxt - e.slot)),
                dt_s=max(times[i + 1] - times[i], 1e-3),
            )
        out.append(e)
    return out
