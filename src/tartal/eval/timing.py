"""Timing fidelity: does the tab play its notes at the song's timestamps, with the song's pauses?

Playback time of a tab slot comes from the tab alone (what alphaTab plays): ``start_s`` (audio
time of slot 0) plus the beat starts from ``render.tempo.tempo_map`` (the same tempo changes the
renderer writes), plus the slot's fraction of its beat. One beat = one quarter (``(bpb, 4)``).

``timing_report(tab, ls)`` compares that with the lead sheet:
- ``onset_err_ms``: |tab time - real onset| for every melody note the tab plays at its slot
  (includes the 16th-grid quantisation, so ~1/2 slot at most when the tempo map is right);
- ``rests_kept``: share of the lead sheet's melody pauses (>= 1 slot) that are still silent in the
  tab's melody;
- ``onsets_kept``: share of lead-sheet melody onsets that the tab still plays;
- ``pitch_exact`` / ``pitch_class``: of the notes played at their slot, share with the same pitch /
  the same pitch class (octave moves count only for the latter).
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from tartal.render.tempo import beat_slots, playback_beat_starts
from tartal.schema import LeadSheet, TabIR


def beat_starts(tab: TabIR) -> list[float]:
    """Audio time (s) of every beat start as the rendered tab plays it, plus the last beat's end."""
    t0 = tab.start_s or 0.0
    return [t0 + t for t in playback_beat_starts(tab)]


def bar_starts(tab: TabIR) -> list[float]:
    """Audio time (s) of every bar start, plus the end of the last bar."""
    return beat_starts(tab)[:: tab.time_sig[0]]


def slot_time(tab: TabIR, slot: int | float, starts: list[float] | None = None) -> float:
    """Audio time (s) at which the tab plays ``slot`` (``starts`` = ``beat_starts(tab)``)."""
    starts = starts or beat_starts(tab)
    step = beat_slots(tab)
    k = min(int(slot // step), len(starts) - 2)  # past the end: extend the last beat
    return starts[k] + (slot - k * step) / step * (starts[k + 1] - starts[k])


@dataclass(frozen=True)
class TimingReport:
    n_notes: int
    onset_err_ms_median: float
    onset_err_ms_p95: float
    onset_err_ms_max: float
    rests_kept: float
    onsets_kept: float
    pitch_exact: float
    pitch_class: float


def _melody(tab: TabIR) -> list[tuple[int, int, int]]:
    """(slot, end slot, midi) of every melody note in the tab, by slot."""
    out = []
    for bar in tab.bars:
        for e in bar.events:
            for n in e.notes:
                if n.role == "melody":
                    out.append((e.slot, e.slot + e.dur_slots, n.midi))
    return sorted(out)


def timing_report(tab: TabIR, ls: LeadSheet) -> TimingReport:
    starts = beat_starts(tab)
    mel = _melody(tab)
    by_slot = {s: m for s, _, m in mel}
    tab_starts = [s for s, _, _ in mel]
    notes = ls.melody.notes

    errs, exact, pclass = [], 0, 0
    for n in notes:
        if n.slot in by_slot:
            errs.append(abs(slot_time(tab, n.slot, starts) - n.onset) * 1000.0)
            exact += by_slot[n.slot] == n.midi
            pclass += by_slot[n.slot] % 12 == n.midi % 12

    def sounding(slot: int) -> bool:
        k = bisect_right(tab_starts, slot) - 1
        return k >= 0 and mel[k][0] <= slot < mel[k][1]

    gaps = [
        a.slot + a.dur_slots for a, b in pairwise(notes) if b.slot - (a.slot + a.dur_slots) >= 1
    ]
    kept = sum(not sounding(g) for g in gaps)
    played = len(errs)
    e = np.asarray(errs) if errs else np.zeros(1)
    return TimingReport(
        n_notes=len(notes),
        onset_err_ms_median=round(float(np.median(e)), 1),
        onset_err_ms_p95=round(float(np.percentile(e, 95)), 1),
        onset_err_ms_max=round(float(e.max()), 1),
        rests_kept=round(kept / len(gaps), 4) if gaps else 1.0,
        onsets_kept=round(played / len(notes), 4) if notes else 1.0,
        pitch_exact=round(exact / played, 4) if played else 0.0,
        pitch_class=round(pclass / played, 4) if played else 0.0,
    )
