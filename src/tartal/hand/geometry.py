"""Fret geometry in millimetres (equal temperament).

Fret n sits at d(n) = L * (1 - 2**(-n/12)) from the nut, for scale length L. Every mm calculation
uses absolute frets (capo + relative fret); open strings (relative fret 0) are not fretted.
"""

from __future__ import annotations

from collections.abc import Iterable


def fret_pos_mm(n: float, L: float) -> float:
    """Distance (mm) from the nut to fret ``n`` on a scale of length ``L`` mm."""
    if L <= 0:
        raise ValueError(f"scale length must be > 0, got {L}")
    if n < 0:
        raise ValueError(f"fret must be >= 0, got {n}")
    return L * (1.0 - 2.0 ** (-n / 12.0))


def fret_width_mm(n: int, L: float) -> float:
    """Width (mm) of the space between fret ``n`` and fret ``n + 1``."""
    return fret_pos_mm(n + 1, L) - fret_pos_mm(n, L)


def span_mm(abs_frets: Iterable[int], L: float) -> float:
    """Hand stretch (mm) between the lowest and highest fretted absolute fret.

    Only frets > 0 count; returns 0 when fewer than two notes are fretted.
    """
    fretted = [f for f in abs_frets if f > 0]
    if len(fretted) < 2:
        return 0.0
    return fret_pos_mm(max(fretted), L) - fret_pos_mm(min(fretted), L)


def fret_span(notes: Iterable[tuple[int, int]]) -> int:
    """Highest minus lowest fretted fret of ``(string, fret_rel)`` notes (0 below two)."""
    fretted = [f for _, f in notes if f > 0]
    return max(fretted) - min(fretted) if fretted else 0


def event_span_mm(notes: Iterable[tuple[int, int]], capo: int, L: float) -> float:
    """Span (mm) of an event's ``(string, fret_rel)`` notes, measured on abs frets capo + fret."""
    return span_mm((capo + fret for _, fret in notes if fret > 0), L)
