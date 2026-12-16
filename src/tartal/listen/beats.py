"""Beats and downbeats with Beat This! (``dbn=False``: never madmom), then bars and meter.

``detect_beats`` needs the ``models`` extra; ``build_beats`` is pure.
"""

from __future__ import annotations

import itertools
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


def build_beats(
    beat_t: npt.ArrayLike, down_t: npt.ArrayLike, beats_per_bar: int | None = None
) -> tuple[list[Beat], int]:
    """Number bars from a downbeat so slot 0 sits on a bar line.

    beats_per_bar = mode of beats between detected downbeats (4 if unknown). If the first
    detected downbeat comes late, whole bars are counted back from it; the remaining pickup
    (< 1 bar) is dropped. A detected downbeat always starts a new bar. A given
    ``beats_per_bar`` (the user's override) wins: then only the first detected downbeat
    anchors the bars and every bar has exactly that many beats.
    """
    beat_t = np.sort(np.asarray(beat_t, dtype=np.float64))
    down_t = np.sort(np.asarray(down_t, dtype=np.float64))
    is_down = _is_downbeat(beat_t, down_t)
    down_idx = np.flatnonzero(is_down)
    gaps = np.diff(down_idx)
    bpb = Counter(gaps.tolist()).most_common(1)[0][0] if len(gaps) else 4
    bpb = int(min(max(beats_per_bar or bpb, 2), 12))
    if beats_per_bar is not None:
        is_down = np.zeros_like(is_down)
        is_down[down_idx[:1]] = True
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


IRREGULAR_SHARE = 0.15  # share of beat gaps off the local median by more than ...
IRREGULAR_DEV = 0.25  # ... this ratio: the beat tracker lost the pulse
PICKUP_RATIO = 0.6  # a downbeat gap under this share of the median bar is a pickup
ONSET_MERGE_S = 0.03
PREFERRED_BEAT_S = 0.5  # 120 bpm: pick the beat unit closest to this


MISSING_RATIO = 1.8  # a beat gap this many times the median holds missing beats


def fill_missing_beats(beat_t: npt.ArrayLike) -> tuple[npt.NDArray[np.float64], int]:
    """Split gaps of at least ``MISSING_RATIO`` median beats into even beats; also how many added.

    Two failures on sung recordings: no beats at all in a rubato stretch (one "beat" of 11 s), and
    a stretch tracked at half speed (every gap twice the median). Detected beats never move and
    downbeats stay downbeats (``build_beats`` adds the bar lines in between), so a song without
    such gaps is unchanged.
    """
    b = np.sort(np.asarray(beat_t, dtype=np.float64))
    gaps = np.diff(b)
    if len(gaps) < 4:
        return b, 0
    med = float(np.median(gaps))
    out = [b[:1]]
    for a, z in itertools.pairwise(b):
        k = round((z - a) / med) if med > 0 and z - a >= MISSING_RATIO * med else 1
        out.append(np.linspace(a, z, k + 1)[1:])
    filled = np.concatenate(out)
    return filled, len(filled) - len(b)


def irregular(beat_t: npt.ArrayLike) -> bool:
    """True when many beat gaps stray from their local median (rubato solo instruments)."""
    b = np.sort(np.asarray(beat_t, dtype=np.float64))
    ibi = np.diff(b)
    if len(ibi) < 4:
        return False
    local = np.array([np.median(ibi[max(0, k - 3) : k + 4]) for k in range(len(ibi))])
    off = np.abs(ibi / local - 1.0) > IRREGULAR_DEV
    return bool(off.mean() > IRREGULAR_SHARE)


def pulses_per_bar(onsets: npt.ArrayLike, down_t: npt.ArrayLike) -> float | None:
    """Median over bars of (bar length / median gap between the bar's note onsets).

    Measured bar by bar so rubato cancels out; chords (onsets within 30 ms) count once.
    """
    on = np.sort(np.asarray(onsets, dtype=np.float64))
    down = np.sort(np.asarray(down_t, dtype=np.float64))
    if len(on) < 8 or len(down) < 2:
        return None
    groups = [on[0]]
    for t in on[1:]:
        if t - groups[-1] > ONSET_MERGE_S:
            groups.append(t)
    g = np.array(groups)
    ratios = []
    for a, b in itertools.pairwise(down):
        x = g[(g >= a - ONSET_MERGE_S) & (g < b - ONSET_MERGE_S)]
        ioi = np.diff(np.append(x, b))
        ioi = ioi[ioi > 0.06]
        if len(ioi) >= 3:
            ratios.append((b - a) / float(np.median(ioi)))
    return float(np.median(ratios)) if len(ratios) >= 2 else None


def meter_from_pulse(pulses: float, bar_s: float) -> int | None:
    """Beats per bar from pulses per bar and the bar length.

    Valid counts are bpb * u (2-4 beats of u = 1-4 pulses); the one nearest ``pulses`` wins,
    then a duple beat (u = 1, 2, 4; compound 6/8 needs the override), then the beat length
    closest to 0.5 s (3/8 with 16ths: 6 pulses -> 3 beats of 2).
    """
    best: tuple[float, float, float, int] | None = None
    for u in (1, 2, 3, 4):
        for bpb in (2, 3, 4):
            n = bpb * u
            beat_s = bar_s * u / n
            err = round(abs(np.log(pulses / n)), 6)
            key = (err, float(u == 3), abs(np.log(beat_s / PREFERRED_BEAT_S)), bpb)
            if best is None or key < best:
                best = key
    return None if best is None or best[0] > np.log(1.25) else best[3]


def regularise_beats(
    beat_t: npt.ArrayLike,
    down_t: npt.ArrayLike,
    onsets: npt.ArrayLike,
    beats_per_bar: int | None = None,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], int] | None:
    """Rebuild beats inside the detected bars when the beats themselves are unreliable.

    On rubato solo instruments Beat This! finds the downbeats but misses or adds beats in
    between. Keep the downbeats (an early one closer than ``PICKUP_RATIO`` bars to the next is
    a pickup and dropped; a gap of k bars gets k-1 bar lines), take beats per bar from the note
    pulse (``meter_from_pulse``) unless given, and space the beats evenly in each bar. Returns
    (beats, downbeats, beats_per_bar), or None when there are too few downbeats or no meter.
    """
    down = np.sort(np.asarray(down_t, dtype=np.float64))
    if len(down) < 3:
        return None
    bar = float(np.median(np.diff(down)))
    while len(down) > 2 and down[1] - down[0] < PICKUP_RATIO * bar:
        down = down[1:]
    keep = [down[0]]
    for t in down[1:]:
        if t - keep[-1] >= PICKUP_RATIO * bar:
            keep.append(t)
    bars: list[float] = [keep[0]]
    for t in keep[1:]:
        k = max(1, round((t - bars[-1]) / bar))
        bars += list(np.linspace(bars[-1], t, k + 1)[1:])
    down = np.array(bars)
    bar = float(np.median(np.diff(down)))
    bpb = beats_per_bar
    if bpb is None:
        pulses = pulses_per_bar(onsets, down)
        bpb = meter_from_pulse(pulses, bar) if pulses else None
    if bpb is None:
        return None
    beats = [np.linspace(a, b, bpb + 1)[:-1] for a, b in itertools.pairwise(down)]
    last = down[-1] - down[-2]
    beats.append(down[-1] + np.arange(bpb) * last / bpb)
    first = (down[1] - down[0]) / bpb
    before = down[0] - first * np.arange(1, int(down[0] / first) + 1)[::-1]
    end = max(float(np.max(beat_t)), down[-1])
    out = np.concatenate([before, *beats])
    return out[out <= end + last], down, bpb
