from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tartal.hand.geometry import event_span_mm, fret_pos_mm, fret_width_mm, span_mm


@pytest.mark.parametrize(
    ("frets", "scale", "expected"),
    [([1, 5], 650, 126.6), ([12, 16], 650, 67.0), ([1, 5], 600, 116.8)],
)
def test_brief_reference_spans(frets, scale, expected):
    assert span_mm(frets, scale) == pytest.approx(expected, abs=0.1)


def test_fret_positions():
    assert fret_pos_mm(0, 650) == 0.0
    assert fret_pos_mm(12, 650) == pytest.approx(325.0)
    assert fret_width_mm(0, 650) == pytest.approx(fret_pos_mm(1, 650))
    assert fret_width_mm(12, 650) < fret_width_mm(1, 650)


def test_span_ignores_open_and_needs_two_fretted():
    assert span_mm([], 650) == 0.0
    assert span_mm([5], 650) == 0.0
    assert span_mm([0, 0, 3], 650) == 0.0
    assert span_mm([0, 1, 0, 2, 3], 650) == pytest.approx(span_mm([1, 3], 650))
    assert span_mm([3, 3], 650) == 0.0


def test_event_span_uses_absolute_frets_with_capo():
    # Capo test: frets rel 2-6 with capo 3 are measured on abs 5-9.
    notes = [(1, 2), (2, 4), (3, 6), (4, 0)]
    assert event_span_mm(notes, 3, 648) == pytest.approx(span_mm([5, 9], 648))
    assert event_span_mm(notes, 3, 648) < event_span_mm(notes, 0, 648)


def test_invalid_input():
    with pytest.raises(ValueError):
        fret_pos_mm(1, 0)
    with pytest.raises(ValueError):
        fret_pos_mm(-1, 650)


frets = st.integers(min_value=0, max_value=20)
dists = st.integers(min_value=0, max_value=6)
scales = st.floats(min_value=500, max_value=700)


@given(st.lists(frets, max_size=6), scales)
def test_span_non_negative(fs, scale):
    assert span_mm(fs, scale) >= 0.0


@given(st.integers(1, 15), dists, dists, scales)
def test_span_monotone_in_fret_distance(start, d1, d2, scale):
    lo, hi = sorted((d1, d2))
    assert span_mm([start, start + lo], scale) <= span_mm([start, start + hi], scale) + 1e-9


@given(st.integers(1, 15), st.integers(1, 6), scales)
def test_span_shrinks_up_the_neck(start, d, scale):
    assert span_mm([start + 1, start + 1 + d], scale) < span_mm([start, start + d], scale)
