from __future__ import annotations

import math

import numpy as np
import pytest

from tartal.eval.baselines import (
    chords_only,
    fret_span_config,
    library_quality,
    lowest_frets,
    naive_tab,
    no_hand_model,
    standard_shape,
)
from tartal.eval.metrics import monotonicity, reach_rate
from tartal.eval.run import evaluate
from tartal.hand.costs import c_phys
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.render.alphatex import render_alphatex
from tartal.schema import ArrangeOptions, HandProfile, TabIR

TUNING = [64, 59, 55, 50, 45, 40]
PROFILE = HandProfile()


def _events(tab):
    return [
        (e.slot, e.dur_slots, [(n.string, n.fret) for n in e.notes])
        for b in tab.bars
        for e in b.events
    ]


# --- system 1 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("root", "quality", "frets"),
    [
        (0, "maj", [0, 1, 0, 2, 3]),  # open C, not the 3-string triad with a lower top fret
        (7, "maj", [3, 0, 0, 0, 2, 3]),  # open G
        (5, "maj", [1, 1, 2, 3, 3, 1]),  # F: E-shape barre at fret 1
        (10, "maj", [1, 3, 3, 3, 1]),  # Bb: A-shape barre at fret 1
        (6, "min", [2, 2, 2, 4, 4, 2]),  # F#m
        (9, "min9", [0, 1, 0, 2, 0]),  # Am9 -> Am7
    ],
)
def test_standard_shapes(root, quality, frets) -> None:
    _, notes = standard_shape(root, quality, TUNING)
    assert [f for _, f in notes] == frets


def test_every_root_and_quality_has_a_shape() -> None:
    for root in range(12):
        for q in ("maj", "min", "7", "min7", "maj7", "sus4", "dim", "aug", "min9", "hdim7"):
            _, notes = standard_shape(root, q, TUNING)
            low = max(notes)
            assert (TUNING[low[0] - 1] + low[1]) % 12 == root  # root in the bass
    assert library_quality("sus4") == "5" and library_quality("dim") == "min"


def test_chords_only_strums_once_per_change(ls_of) -> None:
    ls = ls_of(
        [(0, 4, 72)],
        [
            (0, 8, "C:maj", 0, "maj", 0.9),
            (8, 8, "C:maj", 0, "maj", 0.9),  # same chord goes on: no new strum
            (16, 4, "N", None, "N", 0.9),
            (20, 12, "D:sus4", 2, "sus4", 0.9),
        ],
    )
    tab = chords_only(ls, PROFILE, 3)
    assert [(s, d) for s, d, _ in _events(tab)] == [(0, 16), (20, 12)]
    assert {n.role for n in tab.bars[0].events[0].notes} == {"bass", "harmony"}
    assert "D:sus4" in tab.warnings[0]
    row = evaluate(tab, ls, song="x", system="chords")
    assert row["chord_coverage"] == 1.0
    assert monotonicity({1: tab, 3: tab, 5: tab}) == 0.0  # the level changes nothing


# --- system 2 ---------------------------------------------------------------------------------


def test_lowest_frets_by_hand() -> None:
    assert lowest_frets([64], TUNING) == [(1, 0)]
    assert lowest_frets([60, 64, 67], TUNING) == [(1, 3), (2, 5), (3, 5)]  # string 1 is taken
    assert lowest_frets([40, 41], TUNING) == [(6, 1)]  # one string for both: the lower drops
    assert lowest_frets([88], TUNING) == [(1, 24)]


def test_naive_tab_by_hand(ls_of) -> None:
    ls = ls_of([(0, 4, 64), (4, 4, 67)])  # 0.25 s per slot
    notes = np.array(
        [
            [0.01, 1.4, 64, 0.5],
            [0.00, 1.0, 48, 0.5],
            [0.02, 1.0, 55, 0.5],
            [0.02, 1.0, 43, 0.5],  # fourth voice: dropped
            [0.02, 1.0, 100, 0.9],  # above the guitar
            [0.02, 1.0, 30, 0.9],  # below the guitar
            [1.00, 1.5, 67, 0.5],
        ]
    )
    tab = naive_tab(notes, ls, PROFILE)
    # the first event is cut at the second onset
    assert _events(tab) == [(0, 4, [(1, 0), (3, 0), (5, 3)]), (4, 2, [(1, 3)])]
    row = evaluate(tab, ls, song="x", system="naive")
    assert row["note_pitch"] == 1.0


def test_naive_ignores_the_hand(ls_of) -> None:
    notes = np.array([[0.0, 1.0, 77, 0.5], [0.0, 1.0, 60, 0.5]])
    tab = naive_tab(notes, ls_of([(0, 4, 77)]), PROFILE)
    assert _events(tab)[0][2] == [(1, 13), (2, 1)]
    assert reach_rate(tab)[120.0] == 0.0


# --- system 3 ---------------------------------------------------------------------------------


def test_fret_rule_ignores_millimetres() -> None:
    mm, frets = level_config(5), fret_span_config(5)
    low, high = [(1, 1), (2, 5)], [(1, 11), (2, 15)]  # both 4 frets: 126 mm and 71 mm
    assert any("mm" in r for r in check(low, 0, PROFILE, mm))
    assert check(low, 0, PROFILE, frets) == []
    assert check(high, 0, PROFILE, mm) == []
    assert any("frets" in r for r in check([(1, 1), (2, 6)], 0, PROFILE, frets))
    # same stretch cost wherever the shape sits: the difference is the neck position only
    w = frets.w
    d = c_phys(high, 0, PROFILE, frets) - c_phys(low, 0, PROFILE, frets)
    assert d == pytest.approx(w.pos * 10 / 12)
    small = HandProfile(max_span_mm=60)
    assert c_phys(low, 0, small, frets) == c_phys(low, 0, PROFILE, frets)


def test_no_hand_model_same_tab_for_every_hand(ls_of) -> None:
    ls = ls_of(
        [(i * 4, 4, m) for i, m in enumerate([72, 74, 76, 77, 79, 77, 76, 74])],
        [(0, 32, "C:maj", 0, "maj", 0.9)],
    )
    data = ls.model_dump()
    data["chords"][0]["pcs"] = [0, 4, 7]
    ls = type(ls).model_validate(data)
    tabs = [
        no_hand_model(ls, HandProfile(max_span_mm=mm), 5, ArrangeOptions(capo=0))
        for mm in (60, 120)
    ]
    assert _events(tabs[0]) == _events(tabs[1])


# --- all --------------------------------------------------------------------------------------


def test_empty_inputs_give_valid_tabs_and_metrics(ls_of) -> None:
    ls = ls_of([(0, 4, 64)], [(0, 32, "N", None, "N", 1.0)])
    for tab in (chords_only(ls, PROFILE, 1), naive_tab(np.zeros((0, 4)), ls, PROFILE)):
        assert _events(tab) == [] and tab.warnings
        assert TabIR.model_validate_json(tab.model_dump_json()) == tab
        row = evaluate(tab, ls, song="x", system="s")
        assert row["note_pitch"] == 0.0 and math.isnan(row["chord_coverage"])
        assert render_alphatex(tab)
