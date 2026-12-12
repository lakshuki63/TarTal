from __future__ import annotations

import numpy as np
import pytest

from tartal.listen.sections import label_sections, levenshtein, phrase_sections
from tartal.listen.tonic import estimate_key


def _scale_chroma(tonic, steps, weights=None):
    c = np.zeros(12)
    for k, s in enumerate(steps):
        c[(tonic + s) % 12] = (weights or [1.0] * len(steps))[k]
    return c


def test_d_major_chroma():
    # tonic and fifth emphasised, as in real music
    chroma = _scale_chroma(2, [0, 2, 4, 5, 7, 9, 11], [3, 1, 1.5, 1, 2.5, 1, 0.8])
    tonic, key = estimate_key(chroma)
    assert tonic is not None and key is not None
    assert tonic.pc == 2
    assert tonic.hz == pytest.approx(146.83, abs=0.01)
    assert key.mode == "major"
    assert key.allowed_pcs == [2, 4, 6, 7, 9, 11, 1]
    assert 0.0 < key.confidence <= 1.0


def test_a_minor_chroma():
    chroma = _scale_chroma(9, [0, 2, 3, 5, 7, 8, 10], [3, 1, 2, 1, 2.5, 1, 0.8])
    tonic, key = estimate_key(chroma)
    assert tonic is not None and key is not None
    assert (tonic.pc, key.mode) == (9, "minor")
    assert key.allowed_pcs[0] == 9


def test_silent_chroma_gives_unknown():
    tonic, key = estimate_key(np.zeros(12))
    assert tonic is None
    assert key is not None and key.mode == "unknown" and key.confidence == 0.0


def test_levenshtein():
    assert levenshtein(["C", "G", "A", "F"], ["C", "G", "A", "F"]) == 0
    assert levenshtein(["C", "G", "A", "F"], ["C", "G", "E", "F"]) == 1
    assert levenshtein([], ["C", "G"]) == 2


def test_phrases_are_8_bars():
    secs = phrase_sections(n_slots=16 * 20, slots_per_bar=16)
    assert [(s[0], s[1]) for s in secs] == [(0, 128), (128, 256), (256, 320)]


def test_repeated_chord_sequences_share_a_label():
    verse = ["D", "A", "Bm", "G"] * 2
    chorus = ["G", "G", "D", "D", "Em", "Em", "A", "A"]
    verse_var = ["D", "A", "Bm", "G", "D", "A", "G", "G"]  # 1 change
    assert label_sections([verse, chorus, verse_var, chorus]) == ["A", "B", "A", "B"]


def test_many_distinct_sections_keep_unique_labels():
    seqs = [[str(i)] * 8 for i in range(30)]
    labels = label_sections(seqs)
    assert len(set(labels)) == 30
