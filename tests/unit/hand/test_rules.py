from __future__ import annotations

import pytest

from tartal.hand.fingering import notes_from_frets
from tartal.hand.levels import load_levels
from tartal.hand.rules import check
from tartal.schema import HandProfile

LEVELS = load_levels()
OPEN_C = notes_from_frets([0, 1, 0, 2, 3, None])
F_BARRE = notes_from_frets([1, 1, 2, 3, 3, 1])


def hand(span: float, scale: float = 648.0) -> HandProfile:
    return HandProfile(max_span_mm=span, scale_length_mm=scale)


def test_levels_file_has_all_five():
    assert sorted(LEVELS) == [1, 2, 3, 4, 5]
    assert LEVELS[1].barre == "none"
    assert LEVELS[3].barre == "partial"
    assert LEVELS[5].barre == "full"
    assert [LEVELS[i].max_fret for i in range(1, 6)] == sorted(
        LEVELS[i].max_fret for i in range(1, 6)
    )


def test_f_barre_fails_level1_passes_level4():
    reasons = check(F_BARRE, 0, hand(100), LEVELS[1])
    assert any("barre" in r for r in reasons)
    assert check(F_BARRE, 0, hand(100), LEVELS[4]) == []


def test_full_barre_not_allowed_at_partial_level():
    reasons = check(F_BARRE, 0, hand(100), LEVELS[3])
    assert any("full barre" in r for r in reasons)


def test_open_c_passes_level1():
    assert check(OPEN_C, 0, hand(100), LEVELS[1]) == []


def test_same_shape_fails_low_passes_high_for_small_hand():
    """The core mm-vs-frets claim: an 80 mm hand can't stretch frets 1-5 but can at 12-16."""
    low = notes_from_frets([1, 3, 5, None, None, None])  # abs 1-5
    reasons = check(low, 0, hand(80), LEVELS[5])
    assert any("span" in r for r in reasons)
    # Same relative pattern at abs 12-16 (rel 5-9 with capo 7) fits.
    high = notes_from_frets([5, 7, 9, None, None, None])
    assert check(high, 7, hand(80), LEVELS[5]) == []


def test_capo_span_measured_on_absolute_frets():
    notes = notes_from_frets([2, 4, 6, None, None, None])
    # Abs 5-9 on 648 mm is ~100.1 mm; abs 2-6 is ~119.1 mm.
    assert check(notes, 3, hand(110), LEVELS[5]) == []
    assert any("span" in r for r in check(notes, 0, hand(110), LEVELS[5]))


def test_too_many_fingers():
    four = notes_from_frets([1, 2, 3, 4, None, None])
    assert any("fingers" in r for r in check(four, 0, hand(120), LEVELS[1]))
    assert check(four, 0, hand(120), LEVELS[3]) == []


def test_two_notes_on_one_string():
    reasons = check([(1, 0), (1, 3)], 0, hand(100), LEVELS[5])
    assert any("string 1" in r for r in reasons)


def test_max_fret_is_relative_to_capo():
    notes = [(1, 7)]
    assert any("fret 7" in r for r in check(notes, 0, hand(100), LEVELS[1]))
    assert check([(1, 3)], 5, hand(100), LEVELS[1]) == []


def test_melody_must_be_highest():
    # Melody on string 3 open (G3) under string 1 open (E4): fails.
    notes = [(1, 0), (3, 0)]
    reasons = check(notes, 0, hand(100), LEVELS[1], melody=(3, 0))
    assert any("melody" in r for r in reasons)
    assert check(notes, 0, hand(100), LEVELS[1], melody=(1, 0)) == []
    # Unison with the melody is fine: string 2 fret 5 == string 1 open.
    assert check([(1, 0), (2, 5)], 0, hand(100), LEVELS[3], melody=(1, 0)) == []


def test_melody_not_in_event():
    reasons = check([(1, 0)], 0, hand(100), LEVELS[1], melody=(2, 1))
    assert any("melody" in r for r in reasons)


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_empty_event_passes(level):
    assert check([], 0, hand(100), LEVELS[level]) == []


def test_level_config_cached_and_validated(tmp_path):
    from tartal.hand.levels import level_config

    assert level_config(3) == LEVELS[3]
    (tmp_path / "levels.yaml").write_text("levels:\n  1: " + LEVELS[1].model_dump_json() + "\n")
    with pytest.raises(ValueError, match=r"1\.\.5"):
        load_levels(tmp_path)
