from __future__ import annotations

import itertools

import numpy as np
import pytest

from tartal.listen.chords import (
    RawChord,
    chord_confidence,
    merge_short_spans,
    parse_label,
    quantise_chords,
)


@pytest.mark.parametrize(
    ("label", "root", "quality", "bass", "pcs"),
    [
        ("D:maj", 2, "maj", 2, [2, 6, 9]),
        ("A:min7", 9, "min7", 9, [9, 0, 4, 7]),
        ("G:maj/5", 7, "maj", 2, [7, 11, 2]),
        ("C:min/b7", 0, "min", 10, [0, 3, 7, 10]),
        ("Eb:7", 3, "7", 3, [3, 7, 10, 1]),
        ("F#:dim", 6, "dim", 6, [6, 9, 0]),
        ("Bb:sus4(b7)", 10, "sus4(b7)", 10, [10, 3, 5, 8]),
        ("N", None, "N", None, []),
        ("X", None, "N", None, []),
    ],
)
def test_parse_label(label, root, quality, bass, pcs):
    assert parse_label(label) == (root, quality, bass, pcs)


def test_unknown_quality_falls_back_to_a_triad():
    assert parse_label("C:weird")[3] == [0, 4, 7]
    assert parse_label("C:min11")[3][:3] == [0, 3, 7]


def test_short_span_is_absorbed_by_its_longer_neighbour():
    spans = [RawChord(0.0, 2.0, "C:maj"), RawChord(2.0, 2.1, "E:min"), RawChord(2.1, 3.0, "F:maj")]
    out = merge_short_spans(spans, min_dur=0.25)
    assert [s.label for s in out] == ["C:maj", "F:maj"]
    assert out[0].end == pytest.approx(2.1)
    assert out[1].start == pytest.approx(2.1)


def test_flicker_between_same_chord_is_coalesced():
    spans = [RawChord(0.0, 1.0, "C:maj"), RawChord(1.0, 1.1, "A:min"), RawChord(1.1, 2.0, "C:maj")]
    out = merge_short_spans(spans, min_dur=0.25)
    assert out == [RawChord(0.0, 2.0, "C:maj")]


def test_merge_keeps_coverage_and_order():
    rng = np.random.default_rng(0)
    edges = np.concatenate([[0.0], np.cumsum(rng.uniform(0.05, 1.5, 40))])
    labels = rng.choice(["C:maj", "G:maj", "A:min", "F:maj"], 40)
    spans = [
        RawChord(float(a), float(b), str(lab))
        for a, b, lab in zip(edges[:-1], edges[1:], labels, strict=True)
    ]
    out = merge_short_spans(spans, min_dur=0.3)
    assert out[0].start == 0.0 and out[-1].end == pytest.approx(edges[-1])
    for a, b in itertools.pairwise(out):
        assert a.end == pytest.approx(b.start)
        assert a.label != b.label
    assert all(s.end - s.start >= 0.3 for s in out) or len(out) == 1


def test_confidence_high_for_matching_chroma_low_for_wrong():
    chroma = np.zeros(12)
    chroma[[2, 6, 9]] = 1.0  # D major
    good = chord_confidence(chroma, [2, 6, 9], dur_beats=2.0)
    bad = chord_confidence(chroma, [0, 3, 7], dur_beats=2.0)
    short = chord_confidence(chroma, [2, 6, 9], dur_beats=0.5)
    assert good == pytest.approx(1.0)
    assert 0.0 <= bad < good
    assert short < good
    assert 0.0 <= chord_confidence(np.zeros(12), [], dur_beats=1.0) <= 1.0


def test_quantise_chords_on_grid():
    beats = np.arange(0.0, 8.0, 0.5)
    spans = [RawChord(0.0, 2.0, "D:maj"), RawChord(2.0, 4.0, "A:maj"), RawChord(4.0, 7.5, "N")]
    chroma_t = np.arange(0, 8.0, 0.1)
    chroma = np.zeros((len(chroma_t), 12))
    chroma[:, [2, 6, 9]] = 1.0
    out = quantise_chords(spans, beats, chroma, chroma_t)
    assert [(c.slot, c.dur_slots, c.label) for c in out] == [
        (0, 16, "D:maj"),
        (16, 16, "A:maj"),
        (32, 28, "N"),
    ]
    assert out[0].confidence > out[1].confidence
    assert out[1].pcs == [9, 1, 4]
