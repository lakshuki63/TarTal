"""Seconds -> 16th-note slots on a beat grid that follows tempo drift (01-interfaces §1).

``slot = round(beat_position * subdiv)`` where the beat position is interpolated between the
two surrounding beats (local beat period), and extrapolated with the first/last period
outside the beat list. Slot 0 is ``beat_times[0]``, which the pipeline makes a downbeat.
"""

from __future__ import annotations

from typing import overload

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def beat_position(t: npt.ArrayLike, beat_times: npt.ArrayLike) -> FloatArray:
    b = np.asarray(beat_times, dtype=np.float64)
    t = np.asarray(t, dtype=np.float64)
    if len(b) < 2:
        raise ValueError("need at least 2 beats for a grid")
    idx = np.arange(len(b), dtype=np.float64)
    pos = np.interp(t, b, idx)
    first, last = b[1] - b[0], b[-1] - b[-2]
    pos = np.where(t < b[0], (t - b[0]) / first, pos)
    pos = np.where(t > b[-1], len(b) - 1 + (t - b[-1]) / last, pos)
    return np.asarray(pos, dtype=np.float64)


@overload
def time_to_slot(t: float, beat_times: npt.ArrayLike, subdiv: int = 4) -> int: ...
@overload
def time_to_slot(
    t: npt.NDArray[np.floating], beat_times: npt.ArrayLike, subdiv: int = 4
) -> npt.NDArray[np.int64]: ...
def time_to_slot(
    t: float | npt.NDArray[np.floating], beat_times: npt.ArrayLike, subdiv: int = 4
) -> int | npt.NDArray[np.int64]:
    slots = np.rint(beat_position(t, beat_times) * subdiv).astype(np.int64)
    if np.ndim(t) == 0:
        return int(slots)
    return slots


def slot_to_time(slot: float, beat_times: npt.ArrayLike, subdiv: int = 4) -> float:
    """Inverse of ``time_to_slot`` (exact for slots, linear between beats)."""
    b = np.asarray(beat_times, dtype=np.float64)
    pos = slot / subdiv
    if pos < 0:
        return float(b[0] + pos * (b[1] - b[0]))
    if pos > len(b) - 1:
        return float(b[-1] + (pos - len(b) + 1) * (b[-1] - b[-2]))
    return float(np.interp(pos, np.arange(len(b)), b))


def n_slots(duration_s: float, beat_times: npt.ArrayLike, subdiv: int = 4) -> int:
    return max(1, int(np.ceil(float(beat_position(duration_s, beat_times)) * subdiv - 1e-9)))
