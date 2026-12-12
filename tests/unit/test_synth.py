from __future__ import annotations

import numpy as np

from tartal.listen.synth import synthetic_song


def test_synthetic_song_shape_and_range():
    y = synthetic_song(duration_s=5.0, sr=22050)
    assert y.dtype == np.float32
    assert y.shape == (5 * 22050,)
    assert 0.5 < np.max(np.abs(y)) <= 0.9 + 1e-6


def test_synthetic_song_deterministic():
    assert np.array_equal(synthetic_song(3.0, 16000), synthetic_song(3.0, 16000))
