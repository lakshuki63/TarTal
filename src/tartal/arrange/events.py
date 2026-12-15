"""Lead sheet -> one event per slot where a melody note, a bass note or a chord starts.

Grid facts used here (01-interfaces §1, CONTEXT): slot 0 is ``beats[0]``, a downbeat; a beat falls
on every ``subdiv``-th slot; bar ``b`` covers slots ``[b, b+1) * beats_per_bar * subdiv``.

Indian features (stage 6, when the lead sheet has them and ``indian`` is true):
- ``ornament``: the melody note's ornament as ``(kind, value)``, kept per the level's
  ``ornaments`` (none | slides | all): ``("slide", 0)`` only when the next melody note starts where
  this one ends and has the slide's target pitch; ``("vibrato", 0)``; ``("bend", cents)``;
  ``("grace", semitones from the main note)``.
- Drone regions: chords are ignored there; each event's harmony is Sa + Pa (Sa + Ma when the raga
  has no Pa; Sa alone when it has neither), root and bass Sa, ``drone=True``. Downbeats inside a
  drone region where no melody note sounds get an accompaniment-only ``beat`` event, so the drone
  Sa can ring in the singer's pauses (a held note is never cut).
- ``sam``: the first beat of a tala cycle (only with ``meter.tala``).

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

from tartal.indian.tala import is_sam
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
    ornament: tuple[str, int] | None = None  # (slide|vibrato|bend|grace, value), see module doc
    drone: bool = False  # inside a drone region: harmony = Sa (+ Pa)
    sam: bool = False  # first beat of a tala cycle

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


ORNAMENT_KINDS = {"none": (), "slides": ("slide",), "all": ("slide", "vibrato", "bend", "grace")}


def is_indian(ls: LeadSheet) -> bool:
    """The lead sheet carries Indian features (Listen ran in Indian mode)."""
    return ls.key is not None and ls.key.mode == "raga" and ls.tonic is not None


def drone_pcs(ls: LeadSheet) -> tuple[int, ...]:
    """Sa + Pa (Sa + Ma without Pa, Sa alone without both), as absolute pitch classes."""
    assert ls.tonic is not None
    sa = ls.tonic.pc
    allowed = set(ls.key.allowed_pcs) if ls.key is not None and ls.key.allowed_pcs else None
    for interval in (7, 5):
        if allowed is None or (sa + interval) % 12 in allowed:
            return (sa, (sa + interval) % 12)
    return (sa,)


def _ornaments(
    ls: LeadSheet, mel_notes: Sequence[tuple[int, int, int]], kinds: tuple[str, ...]
) -> dict[int, tuple[str, int]]:
    """slot -> (kind, value) for the kept melody notes whose ornament the level keeps."""
    if not kinds:
        return {}
    src = {n.slot: n for n in ls.melody.notes}
    out: dict[int, tuple[str, int]] = {}
    for k, (slot, dur, midi) in enumerate(mel_notes):
        n = src.get(slot)
        o = n.ornament if n is not None and n.midi == midi else None
        if o is None or o.type not in kinds:
            continue
        if o.type == "slide":
            nxt = mel_notes[k + 1] if k + 1 < len(mel_notes) else None
            if nxt is not None and nxt[0] == slot + dur and nxt[2] == o.to_midi != midi:
                out[slot] = ("slide", 0)
        elif o.type == "vibrato":
            out[slot] = ("vibrato", 0)
        elif o.type == "bend":
            out[slot] = ("bend", round(o.cents))
        elif o.from_midi != midi:  # grace
            out[slot] = ("grace", o.from_midi - midi)
    return out


def build_events(
    ls: LeadSheet, min_note_s: float = 0.0, ornaments: str = "none", indian: bool = True
) -> list[Event]:
    """Merge melody, bass and chord onsets on the slot grid, in slot order.

    ``ornaments``: the level's setting (none | slides | all); ``indian``: use the lead sheet's
    Indian features (drone, ornaments, sam) when it has them.
    """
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
    indian = indian and is_indian(ls)
    orn = _ornaments(ls, mel_notes, ORNAMENT_KINDS[ornaments]) if indian else {}
    regions = [(r.start_slot, r.end_slot) for r in ls.drone] if indian else []
    tala = ls.meter.tala if indian else None

    def in_drone(slot: int) -> bool:
        return any(a <= slot < b for a, b in regions)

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
    # nothing starts under a sliding note: the slide needs the hand and must reach its target
    slides = [(s, s + melody[s][1]) for s, o in orn.items() if o[0] == "slide"]
    for s_slot in [b for b in bass if any(a < b < z for a, z in slides)]:
        del bass[s_slot]
    chord_onsets = {
        c.slot
        for c in chords
        if c.label != "N" and not in_drone(c.slot) and not any(a < c.slot < z for a, z in slides)
    }
    drone_beats: set[int] = set()
    if regions:
        sounding = sorted((s, s + d) for s, (_, d) in melody.items())
        for r_a, r_b in regions:
            for slot in range(-(-r_a // bar_slots(ls)) * bar_slots(ls), r_b, bar_slots(ls)):
                if not any(s <= slot < e for s, e in sounding):
                    drone_beats.add(slot)
    starts = sorted({*melody, *bass, *chord_onsets, *drone_beats})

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
        elif slot in drone_beats and slot not in bass:
            own = min(nxt - slot, bar_slots(ls))
        elif slot in bass:
            own = bass[slot][1]
        else:
            own = nxt - slot
        dur = max(1, min(nxt - slot, own))

        k = bisect_right(chord_starts, slot) - 1
        chord = chords[k] if k >= 0 and slot < chords[k].slot + chords[k].dur_slots else None
        if chord is not None and chord.label == "N":
            chord = None
        drone = in_drone(slot)

        beat_pos = (slot // subdiv) % ls.meter.beats_per_bar if slot % subdiv == 0 else None
        t = onset_t[i]
        t_next = slot_to_time(slot + dur, beats, subdiv) if i + 1 == len(starts) else onset_t[i + 1]
        events.append(
            Event(
                slot=slot,
                dur_slots=dur,
                t_s=t,
                dt_s=max(t_next - t, 1e-3),
                melody_midi=melody[slot][0] if slot in melody else None,
                bass_midi=bass[slot][0] if slot in bass and not drone else None,
                chord_pcs=drone_pcs(ls) if drone else tuple(chord.pcs) if chord else (),
                root_pc=ls.tonic.pc if drone and ls.tonic else chord.root_pc if chord else None,
                bass_pc=ls.tonic.pc if drone and ls.tonic else chord.bass_pc if chord else None,
                chord_conf=1.0 if drone else chord.confidence if chord else 0.0,
                section=section_at(ls, slot),
                beat_pos=beat_pos,
                bar=slot // bar_slots(ls),
                kind="beat" if slot in drone_beats and slot not in melody else "main",
                melody_end=slot + melody[slot][1] if slot in melody else None,
                ornament=orn.get(slot),
                drone=drone,
                sam=is_sam(slot // bar_slots(ls), beat_pos, tala),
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
