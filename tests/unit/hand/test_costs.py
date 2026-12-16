from __future__ import annotations

import math

import pytest

from tartal.hand.costs import EventContext, c_move, c_music, c_phys
from tartal.hand.fingering import notes_from_frets
from tartal.hand.fitts import fit_fitts, hand_position, move_time
from tartal.hand.levels import load_levels
from tartal.schema import HandProfile

LEVELS = load_levels()
P = HandProfile(max_span_mm=100, scale_length_mm=648)


# --- Fitts move cost ---------------------------------------------------------


def test_zero_move_zero_cost():
    assert c_move(5, [(1, 5)], 0.05, 0, P) == 0.0
    # Same abs fret via capo: rel 2 + capo 3 == abs 5.
    assert c_move(5, [(2, 2)], 0.05, 3, P) == 0.0


def test_cost_grows_with_distance():
    costs = [c_move(1, [(1, f)], 0.2, 0, P) for f in (2, 5, 9, 12)]
    assert costs == sorted(costs)
    assert costs[0] < costs[-1]


def test_cost_grows_as_time_shrinks():
    costs = [c_move(1, [(1, 9)], dt, 0, P) for dt in (1.0, 0.4, 0.2, 0.1, 0.05)]
    assert costs == sorted(costs)
    assert costs[-1] > costs[0]


def test_slow_move_costs_only_distance_term():
    c = c_move(1, [(1, 9)], 5.0, 0, P)
    assert 0 < c < 3.0  # 0.01 * D(mm) only
    assert c == pytest.approx(0.01 * (648 * (2 ** (-1 / 12) - 2 ** (-9 / 12))))


def test_open_string_event_is_free_and_keeps_position():
    open_event = [(1, 0), (2, 0)]
    assert c_move(7, open_event, 0.01, 0, P) == 0.0
    assert hand_position(open_event, 0, prev=7) == 7
    assert hand_position([(3, 2)], 1, prev=7) == 3
    # The open event's time is free time to move: a longer dt makes the next move cheaper.
    direct = c_move(1, [(1, 9)], 0.1, 0, P)
    via_open = c_move(1, [(1, 9)], 0.1 + 0.3, 0, P)
    assert via_open < direct


def test_no_previous_position_is_free():
    assert c_move(None, [(1, 9)], 0.05, 0, P) == 0.0


def test_move_time_formula_and_bad_dt():
    mt = move_time(10.0, 20.0, a=0.1, b=0.12)
    assert mt == pytest.approx(0.1 + 0.12 * math.log2(1.5))
    with pytest.raises(ValueError):
        c_move(1, [(1, 3)], 0.0, 0, P)


def test_fit_fitts_recovers_coefficients():
    rows = [(d, w) for d in (5.0, 20.0, 60.0, 120.0) for w in (20.0, 35.0)]
    times = [0.08 + 0.15 * math.log2(1 + d / w) for d, w in rows]
    a, b = fit_fitts([d for d, _ in rows], [w for _, w in rows], times)
    assert a == pytest.approx(0.08)
    assert b == pytest.approx(0.15)
    with pytest.raises(ValueError):
        fit_fitts([1.0], [1.0], [1.0])
    with pytest.raises(ValueError):
        fit_fitts([1.0, 1.0], [1.0, 1.0], [0.2, 0.3])


# --- physical cost -----------------------------------------------------------


def test_c_phys_increases_with_stretch():
    lv = LEVELS[5]
    small = c_phys(notes_from_frets([5, 6, None, None, None, None]), 0, P, lv)
    big = c_phys(notes_from_frets([5, 8, None, None, None, None]), 0, P, lv)
    assert big > small


def test_c_phys_barre_and_open_terms():
    lv = LEVELS[4]
    w = lv.w
    f = c_phys(notes_from_frets([1, 1, 2, 3, 3, 1]), 0, P, lv)
    c = c_phys(notes_from_frets([0, 1, 0, 2, 3, None]), 0, P, lv)
    assert f > c
    assert f > w.barre  # barre penalty is included
    # Open strings are rewarded.
    with_open = c_phys([(1, 0), (2, 1)], 0, P, lv)
    without = c_phys([(2, 1)], 0, P, lv)
    assert with_open == pytest.approx(without - w.open)


def test_c_phys_position_term():
    lv = LEVELS[5]
    low = c_phys([(1, 2)], 0, P, lv)
    high = c_phys([(1, 9)], 0, P, lv)
    assert high - low == pytest.approx(lv.w.pos * 7 / 12)
    # counted from the capo: the same shape costs the same behind any capo
    assert c_phys([(1, 2)], 7, P, lv) == pytest.approx(low)


# --- musical cost ------------------------------------------------------------


def ctx(**kw):
    return EventContext(tuning=tuple(P.tuning), capo=0, **kw)


def test_c_music_melody_terms():
    lv = LEVELS[3]
    # E4 (64) on string 1 open.
    assert c_music([(1, 0)], ctx(melody_midi=64), lv) == 0.0
    assert c_music([(2, 0)], ctx(melody_midi=64), lv) == pytest.approx(lv.w.melody)
    # Melody present but under a higher note: half penalty.
    assert c_music([(1, 3), (2, 5)], ctx(melody_midi=64), lv) == pytest.approx(0.5 * lv.w.melody)


def test_c_music_chord_and_bass_terms():
    lv = LEVELS[3]
    c_maj = (0, 4, 7)
    open_c = notes_from_frets([0, 1, 0, 2, 3, None])  # E C G E C
    full = c_music(open_c, ctx(chord_pcs=c_maj, root_pc=0), lv)
    assert full == 0.0
    # Missing the third (E) and a wrong bass (G on string 6 fret 3).
    partial = c_music([(2, 1), (6, 3)], ctx(chord_pcs=c_maj, root_pc=0), lv)
    assert partial == pytest.approx(lv.w.chord * (1 / 3) + lv.w.bass)
    # A non-chord tone (D) that isn't the melody costs extra.
    wrong = c_music([(2, 1), (2 + 1, 2), (5, 3)], ctx(chord_pcs=c_maj, root_pc=0), lv)
    assert wrong > 0
    # Bass target from the lead sheet's bass note overrides the root.
    assert c_music([(2, 1), (6, 3)], ctx(chord_pcs=c_maj, root_pc=0, bass_midi=43), lv) == (
        pytest.approx(lv.w.chord * (1 / 3))
    )


def test_c_music_empty_context():
    assert c_music([(1, 0)], ctx(), LEVELS[1]) == 0.0
    assert c_music([], ctx(melody_midi=64), LEVELS[1]) == pytest.approx(LEVELS[1].w.melody)
