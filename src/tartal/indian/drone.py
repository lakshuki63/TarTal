"""Drone regions: stretches where the chord recogniser finds no harmony to follow. Pure.

A window of ``window_bars`` bars slides one bar at a time. Inside it, every slot gets the chord
span covering it (none = like ``N``). The window is drone when the mean chord confidence over its
slots is below ``conf_thresh`` (``N`` and uncovered slots count with their own confidence or 0) or
when at least ``n_share`` of its slots have no chord. Drone windows are merged into regions.
In a drone region the arranger plays open-string Sa (and Pa) instead of chord voicings.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

from tartal.schema import ChordSpan, DroneRegion

from .config import DroneCfg, indian_config


def _slot_arrays(chords: Sequence[ChordSpan], n_slots: int) -> tuple[np.ndarray, np.ndarray]:
    conf = np.zeros(n_slots)
    has_chord = np.zeros(n_slots, dtype=bool)
    for c in chords:
        a, b = max(0, c.slot), min(n_slots, c.slot + c.dur_slots)
        if b <= a:
            continue
        conf[a:b] = c.confidence
        has_chord[a:b] = c.label != "N"
    return conf, has_chord


def drone_regions(
    chords: Sequence[ChordSpan],
    n_slots: int,
    slots_per_bar: int,
    conf_thresh: float | None = None,
    window_bars: int | None = None,
    n_share: float | None = None,
    cfg: DroneCfg | None = None,
) -> list[DroneRegion]:
    """Slot ranges with weak or no chords (01-interfaces ``drone``), in slot order."""
    cfg = cfg or indian_config().drone
    conf_thresh = cfg.conf_thresh if conf_thresh is None else conf_thresh
    window_bars = cfg.window_bars if window_bars is None else window_bars
    n_share = cfg.n_share if n_share is None else n_share
    if n_slots <= 0 or slots_per_bar <= 0:
        return []
    conf, has_chord = _slot_arrays(chords, n_slots)
    n_bars = -(-n_slots // slots_per_bar)
    win = min(window_bars, n_bars)
    drone = np.zeros(n_slots, dtype=bool)
    reasons: list[tuple[int, int, str]] = []
    for b in range(0, n_bars - win + 1):
        a, z = b * slots_per_bar, min(n_slots, (b + win) * slots_per_bar)
        no_chord = 1.0 - float(has_chord[a:z].mean())
        mean_conf = float(np.where(has_chord[a:z], conf[a:z], 0.0).mean())
        if no_chord >= n_share:
            reasons.append((a, z, "no_chord"))
        elif mean_conf < conf_thresh:
            reasons.append((a, z, "low_chord_conf"))
        else:
            continue
        drone[a:z] = True
    out: list[DroneRegion] = []
    for a, z, why in reasons:
        if out and a <= out[-1].end_slot:
            last = out[-1]
            reason = last.reason if last.reason == why else "low_chord_conf+no_chord"
            out[-1] = DroneRegion(
                start_slot=last.start_slot, end_slot=max(z, last.end_slot), reason=reason
            )
        else:
            out.append(DroneRegion(start_slot=a, end_slot=z, reason=why))
    return out


def drone_ratio(regions: Sequence[DroneRegion], n_slots: int) -> float:
    """Share of the song's slots inside drone regions."""
    if n_slots <= 0:
        return 0.0
    covered = np.zeros(n_slots, dtype=bool)
    for r in regions:
        covered[r.start_slot : min(n_slots, r.end_slot)] = True
    return float(covered.mean())


def in_drone(regions: Sequence[DroneRegion], slot: int) -> bool:
    return any(r.start_slot <= slot < r.end_slot for r in regions)


def held_tone_share(chroma_frames: npt.ArrayLike, tone_level: float | None = None) -> np.ndarray:
    """Per pitch class: share of frames where it reaches ``tone_level`` of the frame's maximum."""
    level = indian_config().drone.tone_level if tone_level is None else tone_level
    c = np.asarray(chroma_frames, dtype=np.float64).reshape(-1, 12)
    peak = c.max(axis=1, keepdims=True)
    ok = peak[:, 0] > 0
    if not ok.any():
        return np.zeros(12)
    return np.asarray((c[ok] >= level * peak[ok]).mean(axis=0))


def has_drone_tone(
    chroma_frames: npt.ArrayLike, tone_level: float | None = None, tone_share: float | None = None
) -> bool:
    """True if one pitch class sounds through (almost) every frame, as a tanpura's Sa does."""
    share = indian_config().drone.tone_share if tone_share is None else tone_share
    return bool(held_tone_share(chroma_frames, tone_level).max(initial=0.0) >= share)
