"""Melody clean-up: notes from polyphonic transcription, and octave slips. Pure numpy.

Basic Pitch's skyline (``bass.top_line``) has two failure modes on instruments:

- **The lower hand leaks in.** On solo piano the left hand fills the right hand's rests, so the
  "melody" dives into the accompaniment. ``register_floor`` finds the empty pitch band between
  two hands in the note histogram; notes below it are never melody.
- **Octave slips.** A note an octave off its line (G6 in an E5-G5 phrase). ``repair_octaves``
  folds it back next to its neighbours instead of dropping it, so rhythm and note count survive.

Sung melodies (RMVPE) only get ``repair_vocal_octaves``: the same fold, but only for notes the
pitch tracker itself was unsure of. A singer does leap an octave; a confident leap is kept.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import numpy.typing as npt

from .notes import RawNote

VERSION = "instrumental-2"
MIN_BAND = 2  # semitones: narrowest empty band that separates two hands
BAND_NOISE = 0.02  # share of note time allowed inside the band (ghost notes)
MIN_SHARE = 0.15  # each hand holds at least this share of note time
MIN_SEPARATION = 12  # semitones between the two hands' median pitches
NEAR_BEST = 0.99  # bands scoring within 1 % of the best: take the lowest
SLIP_LEAP = 7  # a slip leaps more than a fifth from both neighbours, the same way
SLIP_LAND = 4  # ... and lands within a major third of a neighbour once folded
VOCAL_SLIP_CONF = 0.30  # sung notes at or above this confidence are never folded


def register_floor(events: npt.ArrayLike) -> int | None:
    """Lowest MIDI note the melody may use (the bottom of the empty band over the lower
    hand), or None when the notes form one register.

    ``events``: (N, 4) onset s, offset s, MIDI, amplitude. Notes are weighted by duration.
    A split needs an (almost) empty band of at least ``MIN_BAND`` semitones, a substantial
    share of note time on both sides, and the two sides an octave apart (two hands, not one
    melody with a gap in it). Bands are scored by between-register variance (Otsu); of those
    within 1 % of the best the lowest wins: moving a sparse border pitch (S02's C4) barely
    changes the score, and a floor too high deletes melody notes. A sparse lower-hand pitch
    (A3) costs 5-8 %, so it stays under the floor.
    """
    ev = np.asarray(events, dtype=np.float64).reshape(-1, 4)
    if len(ev) < 8:
        return None
    midi = np.rint(ev[:, 2]).astype(int)
    w = np.clip(ev[:, 1] - ev[:, 0], 0.02, None)
    hist = np.bincount(midi, weights=w, minlength=128)
    total = float(hist.sum())
    lo, hi = int(midi.min()), int(midi.max())
    scores: dict[int, float] = {}
    for a in range(lo + 1, hi):
        for b in range(a + MIN_BAND, hi + 1):  # empty band = [a, b); ties keep the lowest a
            if hist[a:b].sum() > BAND_NOISE * total:
                break
            below, above = hist[:a].sum() / total, hist[b:].sum() / total
            if min(below, above) < MIN_SHARE:
                continue
            if (
                _weighted_median(midi, w, midi >= b) - _weighted_median(midi, w, midi < a)
                < MIN_SEPARATION
            ):
                continue
            # Otsu: between-register variance (compact hands beat an even split)
            mu0 = np.average(midi[midi < a], weights=w[midi < a])
            mu1 = np.average(midi[midi >= b], weights=w[midi >= b])
            scores[a] = max(scores.get(a, 0.0), below * above * (mu1 - mu0) ** 2)
    if not scores:
        return None
    top = max(scores.values())
    return min(a for a, sc in scores.items() if sc >= NEAR_BEST * top)


def _weighted_median(midi: np.ndarray, w: np.ndarray, mask: npt.NDArray[np.bool_]) -> float:
    m, ww = midi[mask], w[mask]
    order = np.argsort(m)
    cum = np.cumsum(ww[order])
    return float(m[order][np.searchsorted(cum, cum[-1] / 2)])


def repair_octaves(notes: list[RawNote]) -> list[RawNote]:
    """Fold single-note octave slips back to their line; everything else is unchanged.

    A note is a slip when it leaps more than ``SLIP_LEAP`` semitones from both neighbours in
    the same direction and one octave the other way lands within ``SLIP_LAND`` of a neighbour.
    The first and last notes are never folded (one neighbour is not enough evidence: a phrase
    may start an octave away). Onsets and durations never change.
    """
    folded = fold_octaves([n.midi for n in notes])
    return [n if m == n.midi else replace(n, midi=m) for n, m in zip(notes, folded, strict=True)]


def repair_vocal_octaves(notes: list[RawNote]) -> list[RawNote]:
    """``repair_octaves`` for a sung melody: only notes with confidence < ``VOCAL_SLIP_CONF``.

    Notes tied to an ornament (their own, or the target of a slide) are left alone, so a slide
    still ends on the pitch it names.
    """
    can = [
        n.conf < VOCAL_SLIP_CONF
        and n.ornament is None
        and not (k and (notes[k - 1].ornament or {}).get("type") == "slide")
        for k, n in enumerate(notes)
    ]
    folded = fold_octaves([n.midi for n in notes], can)
    return [n if m == n.midi else replace(n, midi=m) for n, m in zip(notes, folded, strict=True)]


def fold_octaves(midi: list[int], can_fold: list[bool] | None = None) -> list[int]:
    """``repair_octaves`` on bare pitches (left to right, folded notes count as folded).

    ``can_fold``: per note, whether it may be folded at all (default: every note).
    """
    out = list(midi)
    for k in range(1, len(out) - 1):
        if can_fold is not None and not can_fold[k]:
            continue
        m, nbrs = out[k], (out[k - 1], out[k + 1])
        d = [m - x for x in nbrs]
        if all(x > SLIP_LEAP for x in d):
            shift = -12
        elif all(x < -SLIP_LEAP for x in d):
            shift = 12
        else:
            continue
        if min(abs(m + shift - x) for x in nbrs) <= SLIP_LAND:
            out[k] = m + shift
    return out
