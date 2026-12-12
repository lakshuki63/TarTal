"""Beats and downbeats with Beat This! (``dbn=False``: never madmom), then bars and meter.

``detect_beats`` needs the ``models`` extra; ``build_beats`` is pure.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import numpy.typing as npt

from tartal.schema import Beat

from .gpu import resolve_device

SR = 22050
VERSION = "beat_this-1.1.0-final0-dbn0"
PROVENANCE = "beat_this final0 dbn=false"
_DOWNBEAT_TOL_S = 0.07


def detect_beats(mono_22k: np.ndarray, device: str = "auto") -> dict[str, np.ndarray]:
    from beat_this.inference import Audio2Beats

    a2b = Audio2Beats(checkpoint_path="final0", device=resolve_device(device), dbn=False)
    beats, downbeats = a2b(mono_22k, SR)
    del a2b
    return {
        "beats": np.asarray(beats, dtype=np.float64),
        "downbeats": np.asarray(downbeats, dtype=np.float64),
    }


def _is_downbeat(beat_t: np.ndarray, down_t: np.ndarray) -> npt.NDArray[np.bool_]:
    if len(down_t) == 0:
        return np.zeros(len(beat_t), dtype=bool)
    j = np.clip(np.searchsorted(down_t, beat_t), 1, len(down_t) - 1) if len(down_t) > 1 else None
    if j is None:
        return np.asarray(np.abs(beat_t - down_t[0]) <= _DOWNBEAT_TOL_S)
    near = np.minimum(np.abs(beat_t - down_t[j - 1]), np.abs(beat_t - down_t[j]))
    return np.asarray(near <= _DOWNBEAT_TOL_S)


def build_beats(beat_t: npt.ArrayLike, down_t: npt.ArrayLike) -> tuple[list[Beat], int]:
    """Number bars from a downbeat so slot 0 sits on a bar line.

    beats_per_bar = mode of beats between detected downbeats (4 if unknown). If the first
    detected downbeat comes late, whole bars are counted back from it; the remaining pickup
    (< 1 bar) is dropped. A detected downbeat always starts a new bar.
    """
    beat_t = np.sort(np.asarray(beat_t, dtype=np.float64))
    down_t = np.sort(np.asarray(down_t, dtype=np.float64))
    is_down = _is_downbeat(beat_t, down_t)
    down_idx = np.flatnonzero(is_down)
    gaps = np.diff(down_idx)
    bpb = Counter(gaps.tolist()).most_common(1)[0][0] if len(gaps) else 4
    bpb = int(min(max(bpb, 2), 12))
    first = int(down_idx[0]) if len(down_idx) else 0
    origin = first - (first // bpb) * bpb
    beats: list[Beat] = []
    bar, pos = 0, -1
    for k, t in enumerate(beat_t[origin:]):
        idx = origin + k
        detected = bool(is_down[idx])
        if k == 0 or pos + 1 >= bpb or (detected and idx >= first):
            bar, pos = (0, 0) if k == 0 else (bar + 1, 0)
        else:
            pos += 1
        beats.append(Beat(i=k, t=float(t), bar=bar, pos=pos, downbeat=pos == 0))
    return beats, bpb


def tempo_bpm(beat_t: npt.ArrayLike) -> float:
    ibi = np.diff(np.asarray(beat_t, dtype=np.float64))
    ibi = ibi[ibi > 0]
    return float(60.0 / np.median(ibi)) if len(ibi) else 120.0
