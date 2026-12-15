"""Raga pitch set: the pitch classes the melody actually uses (accompaniment filter). Pure.

Allowed = pitch classes holding at least ``min_share`` of the voiced melody duration. They are
returned as absolute pitch classes (0 = C), ordered upwards from Sa (``Key.allowed_pcs`` in the
lead sheet). The arranger rejects accompaniment notes outside the set; the melody is never
filtered.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol


class _Note(Protocol):
    @property
    def midi(self) -> int: ...
    @property
    def onset(self) -> float: ...
    @property
    def offset(self) -> float: ...


def pc_shares(melody_notes: Iterable[_Note]) -> list[float]:
    """Share of melody duration per absolute pitch class."""
    dur = [0.0] * 12
    for n in melody_notes:
        dur[n.midi % 12] += max(0.0, n.offset - n.onset)
    total = sum(dur)
    return [d / total for d in dur] if total > 0 else dur


def allowed_pcs(melody_notes: Iterable[_Note], sa_pc: int, min_share: float = 0.02) -> list[int]:
    """Pitch classes with >= ``min_share`` of the melody's duration, upwards from Sa."""
    shares = pc_shares(melody_notes)
    if not any(shares):
        return []
    return [(sa_pc + k) % 12 for k in range(12) if shares[(sa_pc + k) % 12] >= min_share]
