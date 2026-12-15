"""Tala: regroup the beat grid into vibhag bars starting on sam. Pure.

The user names the tala and the sam beat (CLI ``tartal listen --tala teentaal --sam-beat 3``;
UI on day 10). ``sam_beat`` is an index into the lead sheet's beats as detected without a tala.
Beats before sam are dropped (like the pickup before the first downbeat); from sam on, bars follow
the vibhag: teentaal 4+4+4+4 and keherwa 4+4 -> 4-beat bars, dadra 3+3 -> 3-beat bars. Rupak
(3+2+2) has uneven vibhags: it is written as one 7-beat bar per cycle (uneven bars were the first
item in the stage-6 cut order). Sam = the first beat of every cycle; the arranger weights the bass
there more.
"""

from __future__ import annotations

from collections.abc import Sequence

from tartal.schema import Beat

from .config import indian_config

VERSION = "tala-1"
TALAS: dict[str, int] = {"dadra": 6, "rupak": 7, "keherwa": 8, "teentaal": 16}


def vibhag(tala: str) -> list[int]:
    """Beats per vibhag, e.g. teentaal [4, 4, 4, 4]."""
    talas = indian_config().talas
    if tala not in talas:
        raise ValueError(f"unknown tala {tala!r}; known: {sorted(talas)}")
    return list(talas[tala].vibhag)


def bar_beats(tala: str) -> int:
    """Beats per written bar: the vibhag when all are equal, else the whole cycle (rupak)."""
    v = vibhag(tala)
    return v[0] if len(set(v)) == 1 else sum(v)


def bars_per_cycle(tala: str) -> int:
    return TALAS[tala] // bar_beats(tala)


def regroup(beats: Sequence[Beat], tala: str, sam_beat: int = 0) -> list[Beat]:
    """Beats from sam on, renumbered into vibhag bars (``bar``, ``pos``, ``downbeat``)."""
    if tala not in TALAS:
        raise ValueError(f"unknown tala {tala!r}; known: {sorted(TALAS)}")
    if not 0 <= sam_beat < len(beats):
        raise ValueError(f"sam_beat {sam_beat} outside the {len(beats)} beats")
    bpb = bar_beats(tala)
    return [
        Beat(i=k, t=b.t, bar=k // bpb, pos=k % bpb, downbeat=k % bpb == 0)
        for k, b in enumerate(beats[sam_beat:])
    ]


def is_sam(bar: int, beat_pos: int | None, tala: str | None) -> bool:
    """True on the first beat of a tala cycle (never without a tala)."""
    if tala is None or beat_pos != 0:
        return False
    return bar % bars_per_cycle(tala) == 0
