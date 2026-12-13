"""Tempo map: playback lands on the song's beats with few tempo marks."""

from __future__ import annotations

import itertools
import random

import pytest

from tartal.render.tempo import MAX_ERR_S, playback_beat_starts, tempo_map
from tartal.schema import Bar, HandProfile, TabIR, TabSummary


def tab_with(beat_tempos: list[list[float]], bpb: int = 4) -> TabIR:
    return TabIR(
        leadsheet_sha="x",
        profile=HandProfile(),
        level=1,
        tuning=[64, 59, 55, 50, 45, 40],
        tempo_bpm=100.0,
        time_sig=(bpb, 4),
        bars=[
            Bar(index=i, tempo_bpm=bpb * 60 / sum(60 / t for t in bt), beat_tempos=bt)
            for i, bt in enumerate(beat_tempos)
        ],
        summary=TabSummary(
            total_cost=0,
            max_span_mm=0,
            fast_moves=0,
            melody_coverage=1,
            chord_coverage=0,
            difficulty=0,
        ),
    )


def real_starts(beat_tempos: list[list[float]]) -> list[float]:
    return [0.0, *itertools.accumulate(60 / t for bar in beat_tempos for t in bar)]


def test_constant_tempo_is_one_mark() -> None:
    assert tempo_map(tab_with([[90.0] * 4] * 8)) == [(0, 90.0)]


def test_steady_bars_change_only_at_bar_starts_with_decimals() -> None:
    bars = [[120.0] * 4, [130.43] * 4, [109.09] * 4, [109.09] * 4]
    changes = tempo_map(tab_with(bars))
    assert [s for s, _ in changes] == [0, 16, 32]
    assert [b for _, b in changes] == pytest.approx([120.0, 130.43, 109.09], abs=0.02)


def test_bar_starts_land_on_the_real_downbeats() -> None:
    rng = random.Random(0)
    bars = [[round(rng.uniform(80, 130), 2)] * 4 for _ in range(30)]
    tab = tab_with(bars)
    played, real = playback_beat_starts(tab), real_starts(bars)
    for b in range(31):
        assert played[4 * b] == pytest.approx(real[4 * b], abs=0.002)


def test_jittery_beats_stay_within_the_error_bound() -> None:
    rng = random.Random(1)
    bars = [[round(60 / rng.uniform(0.40, 0.62), 2) for _ in range(4)] for _ in range(20)]
    tab = tab_with(bars)
    played, real = playback_beat_starts(tab), real_starts(bars)
    worst = max(abs(p - r) for p, r in zip(played, real, strict=True))
    assert worst <= MAX_ERR_S + 0.005  # + integer rounding of a mid-bar tempo
    assert all(b == round(b) for s, b in tempo_map(tab) if s % 16)  # mid-bar: whole bpm


def test_tracker_jitter_needs_few_marks() -> None:
    rng = random.Random(2)  # +-10 ms around 0.5 s: like Beat This! frame jitter
    bars = [[round(60 / (0.5 + rng.uniform(-0.01, 0.01)), 2) for _ in range(4)] for _ in range(20)]
    tab = tab_with(bars)
    played, real = playback_beat_starts(tab), real_starts(bars)
    assert max(abs(p - r) for p, r in zip(played, real, strict=True)) <= MAX_ERR_S + 0.005
    assert sum(1 for s, _ in tempo_map(tab) if s % 16) <= 4  # mid-bar marks out of 60 beats


def test_bars_without_beat_tempos_use_the_bar_tempo() -> None:
    tab = tab_with([[100.0] * 4] * 2)
    tab.bars[1].beat_tempos = None
    tab.bars[1].tempo_bpm = 110.0
    assert tempo_map(tab) == [(0, 100.0), (16, 110.0)]
