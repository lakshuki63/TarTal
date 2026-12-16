"""Octave per melody phrase: the contour survives, outliers do not move the song, capo helps."""

from __future__ import annotations

from itertools import pairwise

import pytest

from tartal.arrange.arranger import arrange
from tartal.arrange.register import choose_registers, split_phrases
from tartal.hand.costs import c_phys
from tartal.hand.levels import level_config
from tartal.schema import ArrangeOptions, HandProfile

PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0)
W = level_config(1).w
L1 = (55, 69)  # level 1, no capo: G3 (open string 3) to A4 (fret 5, string 1)


def melody_of(tab):
    return [n for b in tab.bars for e in b.events for n in e.notes if n.role == "melody"]


def test_split_phrases_at_rests() -> None:
    assert split_phrases([0, 0.5, 1.5, 2.0], [0.5, 1.0, 2.0, 2.5]) == [0, 0, 1, 1]
    assert split_phrases([], []) == []


def test_in_range_melody_stays_put_for_free() -> None:
    assert choose_registers([60, 64, 67], [0, 0, 0], *L1, W) == ([0, 0, 0], 0.0)
    assert choose_registers([], [], *L1, W) == ([], 0.0)


def test_a_few_outliers_do_not_move_the_song() -> None:
    midi = [62, 64, 65, 67] * 10 + [81, 81]  # 5 % out of range
    shifts, cost = choose_registers(midi, [0] * len(midi), *L1, W)
    assert set(shifts) == {0} and cost == 0.0


def test_a_phrase_moves_as_a_whole() -> None:
    midi = [60, 62, 64, 65] * 2 + [74, 76, 77, 69, 74, 76, 77, 72] + [60, 62, 64, 65] * 2
    phrases = [0] * 8 + [1] * 8 + [2] * 8
    shifts, cost = choose_registers(midi, phrases, *L1, W)
    assert shifts == [0] * 8 + [-12] * 8 + [0] * 8
    assert cost == pytest.approx(8 * W.off_register + 2 * W.phrase_octave)


def test_low_song_moves_up_whole() -> None:
    shifts, _ = choose_registers([45, 47, 48, 50] * 3, [0] * 6 + [1] * 6, *L1, W)
    assert set(shifts) == {12}


def test_contour_kept_inside_phrases(make_ls) -> None:
    high = [(0, 4, 74), (4, 4, 76), (8, 4, 79), (12, 4, 76), (16, 4, 74), (20, 4, 72)]
    tab = arrange(make_ls(high), PROFILE, 1, ArrangeOptions(capo=0))
    got = [n.midi for n in melody_of(tab)]
    assert [b - a for a, b in pairwise(got)] == [b - a for (*_, a), (*_, b) in pairwise(high)]


def test_auto_capo_keeps_a_high_voice_in_its_register(make_ls) -> None:
    # 62-76 needs all of level 1's range: no octave fits without a capo, capo 7 fits as sung
    high = [(4 * k, 4, m) for k, m in enumerate([62, 64, 72, 76, 74, 76, 72, 62] * 4)]
    ls = make_ls(high, n_bars=8)
    tab = arrange(ls, PROFILE, 1)
    assert tab.capo > 0 and [n.midi for n in melody_of(tab)] == [m for *_, m in high]


def test_capo_does_not_make_the_same_shape_harder() -> None:
    cfg, shape = level_config(1), [(2, 3)]
    cost = [c_phys(shape, capo, PROFILE, cfg) for capo in (0, 3, 7)]
    assert cost == pytest.approx([cost[0]] * 3)


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_melody_never_on_the_bass_strings(song, golden_ls, level) -> None:
    top = 3 if level <= 3 else 4
    for ls in (song, golden_ls):
        assert all(n.string <= top for n in melody_of(arrange(ls, PROFILE, level)))


def test_level_3_really_plays_its_one_note_fills(song) -> None:
    """An empty fill must cost more than a good one, or the arpeggio texture goes silent."""
    tab = arrange(song, PROFILE, 3)
    fills = [
        e
        for b in tab.bars
        for e in b.events
        if e.notes and {n.role for n in e.notes} == {"harmony"}
    ]
    assert fills and all(len(e.notes) == 1 for e in fills)
