"""Finger counting with barres.

A note is ``(string, fret_rel)``; strings 1 = high E ... 6 = low E, frets relative to the capo.
Fretted notes have fret_rel > 0. Simple count model (no finger order, no per-finger stretch);
that is a stated limitation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Note = tuple[int, int]  # (string 1..6, fret relative to capo)
MAX_FINGERS = 4  # fretting fingers on the left hand (thumb not used)


@dataclass(frozen=True)
class Fingering:
    fingers: int
    barre: tuple[int, int, int] | None  # (abs_fret, first_string, last_string), first < last
    position: int | None  # abs fret of the index finger; None if all open

    @property
    def barre_kind(self) -> Literal["partial", "full"] | None:
        """Partial barre covers 2-4 strings, full covers 5-6."""
        if self.barre is None:
            return None
        _, first, last = self.barre
        return "full" if last - first + 1 >= 5 else "partial"


def validate_notes(notes: Sequence[Note]) -> None:
    for string, fret in notes:
        if not 1 <= string <= 6:
            raise ValueError(f"string must be 1..6, got {string}")
        if not 0 <= fret <= 24:
            raise ValueError(f"fret must be 0..24, got {fret}")


def notes_from_frets(frets: Sequence[int | None]) -> tuple[Note, ...]:
    """``[s1, ..., s6]`` frets (``None`` = muted) to ``(string, fret)`` notes."""
    if len(frets) != 6:
        raise ValueError(f"need 6 frets (strings 1..6), got {len(frets)}")
    return tuple((i + 1, f) for i, f in enumerate(frets) if f is not None)


def finger(notes: Sequence[Note], capo: int) -> Fingering:
    """Count fretting fingers and detect a barre.

    Barre: at the lowest fretted abs fret there are >= 2 notes and no played string between them
    sits below that fret (an open string breaks it). The barre is only used when it is needed,
    i.e. when more than ``MAX_FINGERS`` notes are fretted; otherwise each note gets its own finger
    (open A ``0 2 2 2 0 x`` and Em are not barres). With a barre, fingers = 1 + fretted notes
    above the barre fret; without, fingers = number of fretted notes.
    """
    validate_notes(notes)
    fretted = [(s, capo + f) for s, f in notes if f > 0]
    if not fretted:
        return Fingering(fingers=0, barre=None, position=None)
    low = min(f for _, f in fretted)
    at_low = sorted(s for s, f in fretted if f == low)
    barre: tuple[int, int, int] | None = None
    if len(fretted) > MAX_FINGERS and len(at_low) >= 2:
        first, last = at_low[0], at_low[-1]
        played = {s: capo + f if f > 0 else 0 for s, f in notes}
        if all(played[s] >= low for s in played if first < s < last):
            barre = (low, first, last)
    if barre is None:
        return Fingering(fingers=len(fretted), barre=None, position=low)
    above = sum(1 for _, f in fretted if f > low)
    return Fingering(fingers=1 + above, barre=barre, position=low)
