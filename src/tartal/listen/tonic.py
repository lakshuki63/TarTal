"""Generic key/tonic: Krumhansl–Kessler profiles on mean chroma. Day 6 adds Indian Sa."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from tartal.schema import Key, Tonic

VERSION = "krumhansl-1"
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10)}


def estimate_key(chroma_mean: npt.ArrayLike) -> tuple[Tonic | None, Key]:
    c = np.asarray(chroma_mean, dtype=np.float64)
    if c.shape != (12,) or not np.any(c > 0) or np.ptp(c) == 0:
        return None, Key(mode="unknown", allowed_pcs=[], confidence=0.0)
    scores: list[tuple[float, int, str]] = []
    for mode, profile in (("major", _MAJOR), ("minor", _MINOR)):
        for pc in range(12):
            scores.append((float(np.corrcoef(c, np.roll(profile, pc))[0, 1]), pc, mode))
    r, pc, mode = max(scores)
    conf = round(float(np.clip(r, 0.0, 1.0)), 3)
    tonic = Tonic(
        pc=pc,
        hz=round(440.0 * 2.0 ** ((48 + pc - 69) / 12), 2),
        confidence=conf,
        method="krumhansl_chroma",
    )
    allowed = [(pc + s) % 12 for s in _SCALES[mode]]
    return tonic, Key(mode=mode, allowed_pcs=allowed, confidence=conf)
