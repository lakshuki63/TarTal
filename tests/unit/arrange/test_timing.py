"""Tempo map and timing fidelity: the tab plays at the song's timestamps, with its pauses."""

from __future__ import annotations

import re

import pytest

from tartal.arrange.arranger import arrange
from tartal.eval.timing import bar_starts, slot_time, timing_report
from tartal.render.alphatex import render_alphatex
from tartal.schema import ArrangeOptions, HandProfile

PROFILE = HandProfile()
MELODY = [  # (slot, dur, midi) with pauses: rests at 4-7, 14-15, 24-31
    (0, 2, 64),
    (2, 2, 66),
    (8, 4, 67),
    (12, 2, 69),
    (16, 4, 71),
    (20, 4, 67),
    (32, 4, 64),
    (36, 4, 62),
    (40, 8, 64),
]


def drifting_beats(periods_per_bar: list[float], bpb: int = 4, t0: float = 0.7) -> list[float]:
    """Beat times: a constant beat period inside each bar, a different one per bar."""
    t = [t0]
    for p in periods_per_bar:
        for _ in range(bpb):
            t.append(t[-1] + p)
    return t


@pytest.fixture
def drift_ls(make_ls):
    beats = drifting_beats([0.50, 0.46, 0.55, 0.60])  # 120, 130.4, 109.1, 100 bpm
    return make_ls(melody=MELODY, n_bars=4, beat_times=beats)


def test_bar_tempos_follow_the_beats(drift_ls) -> None:
    tab = arrange(drift_ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    want = [120.0, 130.43, 109.09, 100.0]
    assert [b.tempo_bpm for b in tab.bars] == pytest.approx(want, abs=0.01)
    assert tab.start_s == pytest.approx(0.7)
    starts = bar_starts(tab)
    for b in range(4):
        assert starts[b] == pytest.approx(drift_ls.beats[4 * b].t, abs=0.01)


def test_tab_onsets_land_on_the_song_timestamps(drift_ls) -> None:
    tab = arrange(drift_ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    r = timing_report(tab, drift_ls)
    assert r.onsets_kept == 1.0 and r.pitch_exact == 1.0
    assert r.onset_err_ms_max <= 10.0
    assert r.rests_kept == 1.0


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_every_level_keeps_the_pauses(drift_ls, level) -> None:
    tab = arrange(drift_ls, PROFILE, level, ArrangeOptions(capo=0))
    r = timing_report(tab, drift_ls)
    assert r.rests_kept == 1.0, f"level {level} filled a pause"
    assert r.onset_err_ms_max <= 10.0


def test_jitter_inside_a_bar_stays_under_half_a_slot(make_ls) -> None:
    beats = [0.5 + 0.5 * i + (0.02 if i % 2 else 0.0) for i in range(17)]  # +-20 ms beat jitter
    ls = make_ls(melody=MELODY, n_bars=4, beat_times=beats)
    tab = arrange(ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    r = timing_report(tab, ls)
    assert r.onset_err_ms_median <= 15.0
    assert r.onset_err_ms_p95 <= 0.5 * 125.0  # half a 16th at 120 bpm


def test_slot_time_is_linear_inside_a_bar(drift_ls) -> None:
    tab = arrange(drift_ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    assert slot_time(tab, 16) == pytest.approx(0.7 + 2.0, abs=1e-3)  # bar 1: after 4 x 0.5 s
    assert slot_time(tab, 24) == pytest.approx(0.7 + 2.0 + 0.92, abs=1e-3)  # half of bar 1


def test_rendered_alphatex_carries_the_tempo_map(drift_ls) -> None:
    tab = arrange(drift_ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    tempos = re.findall(r"\\tempo ([0-9.]+)", render_alphatex(tab, with_lead_in=False))
    assert [float(t) for t in tempos] == pytest.approx([120.0, 130.43, 109.09, 100.0], abs=0.01)


def test_report_counts_a_filled_pause(drift_ls) -> None:
    tab = arrange(drift_ls, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    first = tab.bars[0].events[1]  # slot 2, dur 2; the pause 4-7 follows
    first.dur_slots = 6  # now it rings through the pause
    assert timing_report(tab, drift_ls).rests_kept < 1.0
