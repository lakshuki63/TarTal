from __future__ import annotations

import time

import pytest

from tartal.arrange.arranger import arrange
from tartal.arrange.synthetic import tile_leadsheet
from tartal.schema import ArrangeOptions, HandProfile


def test_tile_leadsheet_is_four_minutes(golden_ls) -> None:
    long = tile_leadsheet(golden_ls)
    assert long.beats[-1].t - long.beats[0].t >= 240
    assert len(long.melody.notes) > 8 * len(golden_ls.melody.notes) * 0.9


@pytest.mark.slow
@pytest.mark.parametrize("level", [1, 3, 5])
def test_four_minute_song_under_two_seconds(golden_ls, level) -> None:
    long = tile_leadsheet(golden_ls)
    profile = HandProfile()
    arrange(long, profile, level, ArrangeOptions(capo=0))  # warm caches (levels, imports)
    t = time.perf_counter()
    tab = arrange(long, profile, level, ArrangeOptions(capo=0))
    elapsed = time.perf_counter() - t
    assert tab.bars
    assert elapsed < 2.0, f"level {level}: {elapsed:.2f} s"
