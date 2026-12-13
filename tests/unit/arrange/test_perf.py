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
@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_four_minute_song_under_two_seconds(golden_ls, level) -> None:
    long = tile_leadsheet(golden_ls)
    profile = HandProfile()
    arrange(long, profile, level, ArrangeOptions(capo=0))  # warm caches (levels, imports)
    t = time.perf_counter()
    tab = arrange(long, profile, level, ArrangeOptions(capo=0))
    elapsed = time.perf_counter() - t
    assert tab.bars
    assert elapsed < 2.0, f"level {level}: {elapsed:.2f} s"


@pytest.mark.slow
@pytest.mark.parametrize("level", [1, 5])
def test_capo_search_under_two_seconds_per_capo(song, level) -> None:
    long = tile_leadsheet(song)  # chords + bass: exercises textures and voicings
    profile = HandProfile()
    arrange(long, profile, level, ArrangeOptions(capo=0))  # warm caches
    t = time.perf_counter()
    tab = arrange(long, profile, level, ArrangeOptions(capo="auto"))
    elapsed = time.perf_counter() - t
    assert tab.summary.capo_costs is not None
    assert elapsed < 2.0 * len(tab.summary.capo_costs), f"level {level}: {elapsed:.2f} s"
