"""Fitts-law move time for shifting the fretting hand along the neck.

Hand position = abs fret of the index finger. MT = a + b * log2(1 + D / W) with D the distance (mm)
between positions and W the width of the target fret.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .fingering import Note, finger


def hand_position(notes: Sequence[Note], capo: int, prev: int | None) -> int | None:
    """Index-finger abs fret of an event, or ``prev`` if it uses open strings only."""
    pos = finger(notes, capo).position
    return prev if pos is None else pos


def move_time(D: float, W: float, a: float, b: float) -> float:
    """Fitts move time (s) for distance ``D`` mm to a target of width ``W`` mm."""
    return a + b * math.log2(1.0 + D / W)


def fit_fitts(D: Sequence[float], W: Sequence[float], MT: Sequence[float]) -> tuple[float, float]:
    """Least-squares fit of ``(a, b)`` from timed moves (D mm, W mm, MT s)."""
    if not len(D) == len(W) == len(MT) or len(D) < 2:
        raise ValueError("need >= 2 rows of equal length")
    x = [math.log2(1.0 + d / w) for d, w in zip(D, W, strict=True)]
    n = len(x)
    mx, my = sum(x) / n, sum(MT) / n
    sxx = sum((xi - mx) ** 2 for xi in x)
    if sxx == 0:
        raise ValueError("all moves have the same index of difficulty")
    b = sum((xi - mx) * (yi - my) for xi, yi in zip(x, MT, strict=True)) / sxx
    return my - b * mx, b
