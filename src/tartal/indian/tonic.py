"""Sa (tonic) from the melody's pitch histogram plus drone and bass evidence. Pure numpy.

Voiced pitch is folded to one octave in ``bin_cents`` bins (weighted by confidence) and smoothed
on the circle. The top peaks are the Sa candidates; each is scored

    hist(Sa) + w.pa * hist(Sa + 700 c) + w.drone * drone_chroma(Sa) + w.bass * bass_share(Sa)

(each term normalised to 0..1). Sa keeps its cents (``hz``, for the cents error against an
annotation; the singer need not be tuned to A440) and its pitch class (``pc``, for the capo).
Confidence = the winner's margin over the runner-up, as a share of the winner's score.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

from tartal.schema import Tonic

from .config import TonicCfg, indian_config

VERSION = "sa-1"
METHOD = "pitch_hist+pa+drone+bass"
_C_MIDI = 0  # cents are MIDI * 100, so pitch class 0 (C) sits at 0 cents


def hz_to_cents(f0_hz: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """MIDI * 100 per frame (NaN where unvoiced, i.e. f0 <= 0)."""
    f = np.asarray(f0_hz, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(f > 0, 1200.0 * np.log2(f / 440.0) + 6900.0, np.nan)


def folded_histogram(
    cents: npt.ArrayLike, weights: npt.ArrayLike, cfg: TonicCfg
) -> npt.NDArray[np.float64]:
    """Circular histogram over one octave (bin k = k * bin_cents above C), smoothed, max 1."""
    c = np.asarray(cents, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    ok = np.isfinite(c) & (w > 0)
    n = 1200 // cfg.bin_cents
    if not ok.any():
        return np.zeros(n)
    idx = np.floor(np.mod(c[ok], 1200.0) / cfg.bin_cents + 0.5).astype(np.int64) % n
    hist = np.bincount(idx, weights=w[ok], minlength=n).astype(np.float64)
    if cfg.smooth_cents > 0:
        sigma = cfg.smooth_cents / cfg.bin_cents
        k = np.arange(n)
        d = np.minimum(k, n - k)
        kernel = np.exp(-0.5 * (d / sigma) ** 2)
        hist = np.real(np.fft.ifft(np.fft.fft(hist) * np.fft.fft(kernel)))
        hist = np.maximum(hist, 0.0)
    top = hist.max()
    return hist / top if top > 0 else hist


def _peaks(hist: np.ndarray, count: int, min_sep_bins: float) -> list[int]:
    n = len(hist)
    local = [
        i
        for i in range(n)
        if hist[i] > 0 and hist[i] >= hist[i - 1] and hist[i] >= hist[(i + 1) % n]
    ]
    local.sort(key=lambda i: (-hist[i], i))
    out: list[int] = []
    for i in local:
        if all(min(abs(i - j), n - abs(i - j)) >= min_sep_bins for j in out):
            out.append(i)
        if len(out) == count:
            break
    return out


def _refine(hist: np.ndarray, i: int) -> float:
    """Parabolic peak position (in bins) around bin ``i``."""
    n = len(hist)
    a, b, c = hist[i - 1], hist[i], hist[(i + 1) % n]
    den = a - 2 * b + c
    return i + (0.5 * (a - c) / den if den < 0 else 0.0)


def bass_shares(bass_notes: Sequence[tuple[float, float]] | npt.ArrayLike | None) -> np.ndarray:
    """Share of bass duration per pitch class; rows = (midi, duration_s)."""
    out = np.zeros(12)
    if bass_notes is None:
        return out
    arr = np.asarray(bass_notes, dtype=np.float64).reshape(-1, 2)
    for midi, dur in arr:
        if dur > 0:
            out[round(midi) % 12] += dur
    total = out.sum()
    return out / total if total > 0 else out


def sa_from_cents(
    cents: npt.ArrayLike,
    weights: npt.ArrayLike,
    drone_chroma: npt.ArrayLike | None = None,
    bass_notes: Sequence[tuple[float, float]] | npt.ArrayLike | None = None,
    cfg: TonicCfg | None = None,
) -> Tonic | None:
    """Sa from pitch values in MIDI * 100 cents with weights (frames or notes x duration)."""
    cfg = cfg or indian_config().tonic
    hist = folded_histogram(cents, weights, cfg)
    if not hist.any():
        return None
    n = len(hist)
    chroma = np.zeros(12)
    if drone_chroma is not None:
        ch = np.asarray(drone_chroma, dtype=np.float64).reshape(-1)
        if ch.shape == (12,) and ch.max() > 0:
            chroma = ch / ch.max()
    bass = bass_shares(bass_notes)
    bass = bass / bass.max() if bass.max() > 0 else bass
    pa_bins = round(700 / cfg.bin_cents)
    w = cfg.weights
    scored = []
    for i in _peaks(hist, cfg.candidates, cfg.min_peak_sep_cents / cfg.bin_cents):
        pc = round(i * cfg.bin_cents / 100) % 12
        s = hist[i] + w.pa * hist[(i + pa_bins) % n] + w.drone * chroma[pc] + w.bass * bass[pc]
        scored.append((float(s), i, pc))
    scored.sort(key=lambda x: (-x[0], x[1]))
    best, i, pc = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    cents_sa = (_refine(hist, i) * cfg.bin_cents) % 1200.0
    hz = 440.0 * 2.0 ** ((cents_sa / 100.0 + _C_MIDI - 69) / 12.0)
    lo, hi = cfg.hz_range
    while hz < lo:
        hz *= 2.0
    while hz >= hi:
        hz /= 2.0
    conf = (best - second) / best if best > 0 else 0.0
    return Tonic(
        pc=pc, hz=round(hz, 3), confidence=round(float(np.clip(conf, 0, 1)), 3), method=METHOD
    )


def estimate_sa(
    f0_hz: npt.ArrayLike,
    f0_conf: npt.ArrayLike,
    drone_chroma: npt.ArrayLike | None = None,
    bass_notes: Sequence[tuple[float, float]] | npt.ArrayLike | None = None,
    cfg: TonicCfg | None = None,
) -> Tonic | None:
    """Sa from a voiced f0 track (Hz, 0 = unvoiced) weighted by confidence (01-interfaces §1)."""
    return sa_from_cents(hz_to_cents(f0_hz), f0_conf, drone_chroma, bass_notes, cfg)


def sa_offset_cents(tonic: Tonic) -> float:
    """Sa's distance from the nearest equal-tempered semitone (A440), in -50..50 cents."""
    c = 1200.0 * np.log2(tonic.hz / 440.0) + 6900.0
    return float(c - 100.0 * round(c / 100.0))


def cents_error(est_hz: float, ref_hz: float) -> float:
    """Octave-folded error in cents, in -600..600 (Saraga-style tonic comparison)."""
    d = 1200.0 * np.log2(est_hz / ref_hz)
    return float((d + 600.0) % 1200.0 - 600.0)
