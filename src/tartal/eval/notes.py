"""Tab -> timed note list, the common input of the metrics and the MIDI export. Pure.

Times are the song's audio times as the rendered tab plays them (``eval.timing.slot_time``: the
tab's ``start_s`` plus its tempo map), so they can be compared with the lead sheet in seconds.
Only ``notes``, ``slot`` and ``dur_slots`` are read, never ``shape``/``cost``/``summary``: the
metrics must work on any Tab IR, including baselines that did not use the hand model.
"""

from __future__ import annotations

from dataclasses import dataclass

from tartal.schema import TabIR

from .timing import beat_starts, slot_time


@dataclass(frozen=True)
class TimedNote:
    onset: float  # s
    offset: float  # s
    midi: int
    role: str
    string: int
    fret: int  # relative to the capo
    slot: int
    end_slot: int
    event: int  # index of the event in playing order


def tab_notes(tab: TabIR) -> list[TimedNote]:
    """Every note of the tab, sorted by onset then pitch."""
    starts = beat_starts(tab)
    events = sorted((e for b in tab.bars for e in b.events), key=lambda e: e.slot)
    out = []
    for k, ev in enumerate(events):
        on = slot_time(tab, ev.slot, starts)
        off = slot_time(tab, ev.slot + ev.dur_slots, starts)
        for n in ev.notes:
            out.append(
                TimedNote(
                    on, off, n.midi, n.role, n.string, n.fret, ev.slot, ev.slot + ev.dur_slots, k
                )
            )
    return sorted(out, key=lambda n: (n.onset, n.midi))


def top_voice(tab: TabIR) -> list[TimedNote]:
    """The highest note of every event (the tune as a listener hears it), by onset."""
    best: dict[int, TimedNote] = {}
    for n in tab_notes(tab):
        if n.event not in best or n.midi > best[n.event].midi:
            best[n.event] = n
    return [best[k] for k in sorted(best)]
