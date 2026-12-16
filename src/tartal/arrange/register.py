"""Which octave each melody phrase is played in, for one capo and level.

The tune is recognised by its contour, so octaves change between phrases, never inside one if it
can be helped. A phrase ends at a rest of ``PHRASE_GAP_S``. Each phrase gets one shift, chosen over
the whole song with the generic Viterbi:

- ``w.melody_octave`` per note the shift leaves out of range (``candidates`` will fold it alone);
- ``w.off_register`` per note and octave away from the song's real pitch. ``off_register /
  melody_octave`` = the share of a phrase that must be out of range before moving it pays off
  (0.1: the p10-p90 core decides, a few outliers do not);
- ``w.phrase_octave`` per octave of change between two neighbouring phrases.

The last two are returned as a cost for the arranger's total, so the capo search prefers a capo
that keeps the real register.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

import numpy as np
import numpy.typing as npt

from tartal.hand.levels import Weights

from .viterbi import IntArray, viterbi

PHRASE_GAP_S = 0.4
SHIFTS = (0, -12, 12, -24, 24)  # real octave first: it wins ties


def split_phrases(
    starts: Sequence[float], ends: Sequence[float], gap_s: float = PHRASE_GAP_S
) -> list[int]:
    """Phrase number of every note (``starts`` sorted): a new phrase after a rest >= ``gap_s``."""
    out: list[int] = []
    for k, t in enumerate(starts):
        new = k > 0 and t - ends[k - 1] >= gap_s - 1e-9
        out.append(out[-1] + new if out else 0)
    return out


def choose_registers(
    midi: Sequence[int],
    phrases: Sequence[int],
    lo_midi: int,
    hi_midi: int,
    w: Weights,
) -> tuple[list[int], float]:
    """(octave shift in semitones per note, cost of leaving the real register)."""
    if not midi:
        return [], 0.0
    m = np.asarray(midi)
    ph = np.asarray(phrases)
    shifts = np.array(SHIFTS)
    octaves = np.abs(shifts) // 12
    moved = [w.off_register * int((ph == p).sum()) * octaves for p in range(ph[-1] + 1)]
    change = w.phrase_octave * np.abs(shifts[:, None] - shifts[None, :]) / 12.0
    local = []
    for p, cost in enumerate(moved):
        notes = m[ph == p][:, None] + shifts[None, :]
        out = ((notes < lo_midi) | (notes > hi_midi)).sum(axis=0)
        local.append(w.melody_octave * out + cost)

    def trans(t: int, back: IntArray | None) -> npt.NDArray[np.float64]:
        return np.asarray(change, dtype=np.float64)

    path, _ = viterbi(local, trans)
    cost = sum(float(moved[p][k]) for p, k in enumerate(path))
    cost += sum(float(change[a, b]) for a, b in pairwise(path))
    return [int(shifts[path[p]]) for p in phrases], cost
