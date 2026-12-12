from __future__ import annotations

import pytest

from tartal.hand.fingering import Fingering, finger, notes_from_frets

OPEN_C = notes_from_frets([0, 1, 0, 2, 3, None])
F_BARRE = notes_from_frets([1, 1, 2, 3, 3, 1])


def test_notes_from_frets_skips_muted():
    assert OPEN_C == ((1, 0), (2, 1), (3, 0), (4, 2), (5, 3))
    with pytest.raises(ValueError):
        notes_from_frets([0, 0, 0])


def test_open_c_three_fingers_no_barre():
    assert finger(OPEN_C, 0) == Fingering(fingers=3, barre=None, position=1)


def test_f_full_barre():
    f = finger(F_BARRE, 0)
    assert f.barre == (1, 1, 6)
    assert f.fingers == 4
    assert f.position == 1
    assert f.barre_kind == "full"


def test_barre_moves_with_capo():
    f = finger(F_BARRE, 2)
    assert f.barre == (3, 1, 6)
    assert f.position == 3


def test_partial_barre():
    # Four fretted notes: each gets a finger, no barre needed.
    f = finger(notes_from_frets([2, 3, 4, 2, None, None]), 0)
    assert f == Fingering(fingers=4, barre=None, position=2)
    # Five fretted notes, strings 1-3 at fret 2: partial barre plus two fingers.
    f = finger(notes_from_frets([2, 2, 2, 4, 4, None]), 0)
    assert f.barre == (2, 1, 3)
    assert f.barre_kind == "partial"
    assert f.fingers == 3


def test_same_fret_without_need_is_not_a_barre():
    # Open A and Em put two or three notes on one fret: separate fingers, no barre.
    assert finger(notes_from_frets([0, 2, 2, 2, 0, None]), 0).barre is None
    assert finger(notes_from_frets([0, 0, 0, 2, 2, 0]), 0).fingers == 2


def test_open_string_inside_breaks_barre():
    # Five fretted notes at fret 1 but an open string between them: no barre, 5 fingers.
    f = finger(notes_from_frets([1, 1, 0, 1, 1, 1]), 0)
    assert f.barre is None
    assert f.fingers == 5


def test_all_open():
    f = finger(notes_from_frets([0, 0, 0, 0, 0, 0]), 3)
    assert f == Fingering(fingers=0, barre=None, position=None)
    assert f.barre_kind is None


def test_invalid_notes():
    with pytest.raises(ValueError):
        finger([(7, 0)], 0)
    with pytest.raises(ValueError):
        finger([(1, -1)], 0)
