"""Melody pitch with the vendored RMVPE (needs the ``models`` extra and rmvpe.pt).

Cached raw, before voicing: ``cents`` (RMVPE cents, 10 ms hop) and ``conf`` (max salience).
The voicing threshold is applied afterwards, so day 6 can tune it without rerunning the
model; the raw track is also what day 6 uses for gamak/slides.
"""

from __future__ import annotations

import numpy as np

from .gpu import resolve_device

HOP_S = 0.01
SR = 16000
VOICING_THRESHOLD = 0.03
# First 8 hex digits of the pinned rmvpe.pt SHA-256 (scripts/fetch_weights.py).
WEIGHTS_SHA8 = "6d62215f"
VERSION = f"rmvpe-{WEIGHTS_SHA8}-raw1-src2"
PROVENANCE = f"rmvpe@{WEIGHTS_SHA8}"


def pitch_track(mono_16k: np.ndarray, device: str = "auto") -> dict[str, np.ndarray]:
    from tartal.paths import weights_dir

    from ._rmvpe import RMVPE, salience_to_cents

    weights = weights_dir() / "rmvpe.pt"
    if not weights.exists():
        raise FileNotFoundError(
            f"{weights} missing: run `uv run --extra models python scripts/fetch_weights.py`"
        )
    model = RMVPE(weights, device=resolve_device(device))
    y = np.clip(mono_16k, -1.0, 1.0).astype(np.float32)
    sal = model.salience(y)
    del model
    return {
        "cents": salience_to_cents(sal, threshold=-1.0).astype(np.float32),
        "conf": sal.max(axis=1).astype(np.float32),
    }


def f0_hz(track: dict[str, np.ndarray], threshold: float = VOICING_THRESHOLD) -> np.ndarray:
    """Hz per frame, 0 where unvoiced (RMVPE cents are relative to 10 Hz)."""
    cents = np.asarray(track["cents"], dtype=np.float64)
    hz = 10.0 * 2.0 ** (cents / 1200.0)
    return np.where(np.asarray(track["conf"]) > threshold, hz, 0.0)


def voiced_ratio(f0: np.ndarray, start_s: float, end_s: float, hop: float = HOP_S) -> float:
    a, b = max(0, int(start_s / hop)), min(len(f0), int(np.ceil(end_s / hop)))
    return float(np.mean(f0[a:b] > 0)) if b > a else 0.0
