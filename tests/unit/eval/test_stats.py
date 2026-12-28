"""Paired tests and the benchmark tables, against values worked out by hand."""

from __future__ import annotations

import math

import pytest

from tartal.eval.report import level_monotonicity, per_song
from tartal.eval.stats import holm, mean_std, paired_test

NAN = math.nan


def test_mean_std_skips_nan() -> None:
    assert mean_std([1.0, 3.0, NAN]) == (2.0, pytest.approx(math.sqrt(2)), 2)
    mean, std, n = mean_std([5.0])
    assert (mean, n) == (5.0, 1) and math.isnan(std)
    assert mean_std([NAN])[2] == 0


def test_all_wins_give_the_smallest_exact_p() -> None:
    t = paired_test([2, 3, 4, 5, 6, 7], [1, 1, 1, 1, 1, 1])
    assert (t.n, t.wins, t.losses, t.ties) == (6, 6, 0, 0)
    assert t.p == pytest.approx(2 / 2**6)  # 1 of 64 sign patterns, two-sided
    assert t.effect == 1.0 and t.median_diff == 3.5


def test_rank_biserial_by_hand() -> None:
    # differences +1, +2, -3: ranks 1, 2, 3 -> (1 + 2 - 3) / 6
    assert paired_test([1, 2, 0], [0, 0, 3]).effect == 0.0
    # +3, +2, -1: (3 + 2 - 1) / 6
    assert paired_test([3, 2, 0], [0, 0, 1]).effect == pytest.approx(4 / 6)


def test_identical_and_undefined_pairs() -> None:
    t = paired_test([1.0, 2.0, NAN], [1.0, 2.0, 5.0])
    assert (t.n, t.ties, t.p, t.effect) == (2, 2, 1.0, 0.0)
    assert paired_test([NAN], [1.0]).n == 0


def test_holm_by_hand() -> None:
    # sorted .01 .03 .04 -> x3, x2, x1 -> .03, .06, max(.04, .06)
    out = holm([0.04, NAN, 0.01, 0.03])
    assert math.isnan(out[1])
    assert [out[0], out[2], out[3]] == pytest.approx([0.06, 0.03, 0.06])
    assert holm([0.9, 0.8]) == [1.0, 1.0]


def test_level_monotonicity() -> None:
    assert level_monotonicity({5: 0.3, 1: 0.1, 3: 0.2}) == 1.0
    assert level_monotonicity({1: 0.1, 3: 0.1, 5: 0.2}) == 0.5
    assert math.isnan(level_monotonicity({1: 0.1, 3: NAN}))


def test_per_song_averages_levels_and_skips_undefined_ones() -> None:
    base = {
        "song": "A", "system": "full", "profile_span": 100.0, "experiment": "main",
        "group": "indian", "split": "dev", "duration_s": 30.0, "note_pitch": 1.0,
        "raw_pitch": 1.0, "raw_chroma": 1.0, "chord_coverage": NAN, "reach_own": 1.0,
        "max_span_mm": 0.0, "fast_per_min": 0.0,
    }  # fmt: skip
    rows = [
        {**base, "level": lv, "note_chroma": c, "difficulty": d, "glide_slide_rate": g}
        for lv, c, d, g in [(1, 0.5, 0.1, NAN), (3, 1.0, 0.2, 0.4), (5, 0.9, 0.15, 0.6)]
    ]
    out = per_song(rows)["A", "full", 100.0]
    assert out["note_chroma"] == pytest.approx(0.8)
    assert out["glide_slide_rate"] == pytest.approx(0.5)
    assert out["monotonicity"] == 0.5 and math.isnan(out["chord_coverage"])
