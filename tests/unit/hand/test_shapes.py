from __future__ import annotations

import pytest

from tartal.hand.fingering import notes_from_frets
from tartal.hand.levels import load_levels
from tartal.hand.rules import check
from tartal.hand.shapes import Shape, expand_shapes, load_shapes, voicings
from tartal.schema import HandProfile

LEVELS = load_levels()
SHAPES = load_shapes()
TUNING = (64, 59, 55, 50, 45, 40)
P = HandProfile(max_span_mm=100, scale_length_mm=648)
C_MAJ = (0, 4, 7)
FS_MIN = (6, 9, 1)


def test_load_shapes():
    names = {s.name for s in SHAPES}
    assert {"C", "E_shape_maj", "A_shape_min", "E5"} <= names
    assert all(len(s.frets) == 6 for s in SHAPES)
    c = next(s for s in SHAPES if s.name == "C")
    assert c.frets == (0, 1, 0, 2, 3, None)
    assert not c.movable
    assert c.root_fret == 3


def test_shape_validation():
    with pytest.raises(ValueError):
        Shape(name="bad", quality="maj", root_string=6, frets=(0, 0, 0), movable=False)
    with pytest.raises(ValueError):
        Shape(name="bad", quality="maj", root_string=6, frets=(0, 0, 0, 0, 0, None), movable=False)


def test_movable_shapes_at_every_root():
    e_maj = next(s for s in SHAPES if s.name == "E_shape_maj")
    placed = [p for p in expand_shapes([e_maj], max_fret=12)]
    assert len(placed) == 13  # shifts 0..12 (open E plus 12 barres)
    roots = {(TUNING[5] + p.frets[5]) % 12 for p in placed}  # type: ignore[operator]
    assert roots == set(range(12))
    f = next(p for p in placed if p.shift == 1)
    assert f.frets == (1, 1, 2, 3, 3, 1)


def test_voicings_c_major_includes_open_c():
    vs = voicings(C_MAJ, 0, None, TUNING, 0, LEVELS[1], profile=P)
    assert any(v.notes == notes_from_frets([0, 1, 0, 2, 3, None]) for v in vs)
    for v in vs:
        assert check(v.notes, 0, P, LEVELS[1]) == []


def test_voicings_respect_level():
    vs1 = voicings(FS_MIN, 6, None, TUNING, 0, LEVELS[1], profile=P)
    assert all(v.fingering.barre is None and max(f for _, f in v.notes) <= 5 for v in vs1)
    vs4 = voicings(FS_MIN, 6, None, TUNING, 0, LEVELS[4], profile=P)
    assert any(v.notes == notes_from_frets([2, 2, 2, 4, 4, 2]) for v in vs4)
    assert any(v.fingering.barre is not None for v in vs4)
    assert {v.notes for v in vs1} < {v.notes for v in vs4}


def test_voicings_with_capo_shift_pitch():
    # Capo 2 + open-C fingering sounds D major.
    vs = voicings((2, 6, 9), 2, None, TUNING, 2, LEVELS[1], profile=P)
    assert any(v.notes == notes_from_frets([0, 1, 0, 2, 3, None]) for v in vs)


@pytest.mark.parametrize("melody", [64, 67, 72, 60])
def test_voicings_put_melody_on_top(melody):
    vs = voicings(C_MAJ, 0, melody, TUNING, 0, LEVELS[3], profile=P)
    assert vs, f"no voicing for melody {melody}"
    for v in vs:
        assert v.melody is not None
        pitches = {s: TUNING[s - 1] + f for s, f in v.notes}
        assert pitches[v.melody[0]] == melody
        assert max(pitches.values()) == melody
        assert check(v.notes, 0, P, LEVELS[3], melody=v.melody) == []


def test_voicings_allow_non_chord_melody():
    # D (62) over C major: melody added above a trimmed shape.
    vs = voicings(C_MAJ, 0, 62, TUNING, 0, LEVELS[3], profile=P)
    assert vs
    assert all({(TUNING[s - 1] + f) % 12 for s, f in v.notes} - {2} <= set(C_MAJ) for v in vs)


def test_voicings_deterministic_and_unique():
    a = voicings(C_MAJ, 0, 64, TUNING, 0, LEVELS[5], profile=P)
    b = voicings(C_MAJ, 0, 64, TUNING, 0, LEVELS[5], profile=P)
    assert a == b
    assert len({v.notes for v in a}) == len(a)


def test_voicings_without_profile_and_default_shapes():
    vs = voicings(C_MAJ, 0, None, TUNING, 0, LEVELS[1])
    assert vs


def test_voicings_need_the_root():
    with pytest.raises(ValueError):
        voicings(C_MAJ, 2, None, TUNING, 0, LEVELS[1])


@pytest.mark.parametrize("shape", SHAPES, ids=lambda s: s.name)
def test_every_shape_spells_its_quality(shape):
    from tartal.hand.shapes import QUALITY_INTERVALS

    notes = notes_from_frets(shape.frets)
    root = (TUNING[shape.root_string - 1] + shape.root_fret) % 12
    pcs = {(TUNING[s - 1] + f) % 12 for s, f in notes}
    chord = {(root + i) % 12 for i in QUALITY_INTERVALS[shape.quality]}
    # Every chord tone is present except possibly the fifth (open C7 omits it).
    assert chord - {(root + 7) % 12} <= pcs <= chord
    # The root string holds the lowest root.
    roots = [TUNING[s - 1] + f for s, f in notes if (TUNING[s - 1] + f) % 12 == root]
    assert TUNING[shape.root_string - 1] + shape.root_fret == min(roots)


def test_shape_bad_quality():
    with pytest.raises(ValueError):
        Shape(name="bad", quality="sus9", root_string=1, frets=(0, 0, 0, 0, 0, 0), movable=False)


def test_load_shapes_from_dir(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "shapes:\n  - {name: E5x, quality: '5', root_string: 6, frets: [x, x, x, 2, 2, 0],"
        " movable: true}\n",
        encoding="utf-8",
    )
    (tmp_path / "empty.yaml").write_text("", encoding="utf-8")
    shapes = load_shapes(tmp_path)
    assert [s.name for s in shapes] == ["E5x"]
    vs = voicings((4, 11), 4, None, TUNING, 0, LEVELS[1], shapes=shapes)
    assert vs and vs[0].name == "E5x@0"
