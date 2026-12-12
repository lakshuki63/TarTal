"""Model checks that need the models extra and downloaded weights. Skipped in CI.

Run with: uv run --extra models pytest -m "gpu or slow"
"""

from __future__ import annotations

import numpy as np
import pytest

from tartal.paths import weights_dir

pytestmark = [pytest.mark.gpu, pytest.mark.slow]


def test_rmvpe_tracks_a_sine():
    torch = pytest.importorskip("torch")
    from tartal.listen._rmvpe import RMVPE, SAMPLE_RATE

    path = weights_dir() / "rmvpe.pt"
    if not path.exists():
        pytest.skip("run scripts/fetch_weights.py first")
    t = np.arange(3 * SAMPLE_RATE) / SAMPLE_RATE
    y = (0.5 * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    f0 = RMVPE(path, device=device).f0(y)
    voiced = f0[f0 > 0]
    assert len(voiced) > 0.8 * len(f0)
    cents_err = 1200 * np.log2(np.median(voiced) / 220.0)
    assert abs(cents_err) < 20


def test_beat_this_without_dbn():
    pytest.importorskip("beat_this")
    from beat_this.inference import Audio2Beats

    from tartal.listen.synth import synthetic_song

    sr = 22050
    y = synthetic_song(15.0, sr, bpm=96.0)
    beats, _ = Audio2Beats(checkpoint_path="final0", device="cpu", dbn=False)(y, sr)
    bpm = 60.0 / float(np.median(np.diff(beats)))
    assert abs(bpm - 96.0) < 4 or abs(bpm - 192.0) < 8 or abs(bpm - 48.0) < 2
