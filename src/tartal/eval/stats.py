"""Summaries and paired tests over songs (stage 12). Pure.

The unit is the song: a system's levels are averaged per song first, so ten songs give n = 10, not
n = 30 correlated values. nan (metric not defined for that song) is dropped pairwise.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.stats import rankdata, wilcoxon

NAN = math.nan


def mean_std(values: Sequence[float]) -> tuple[float, float, int]:
    """(mean, sample standard deviation, n) without the nans; std is nan for n < 2."""
    v = np.asarray([x for x in values if not math.isnan(x)], dtype=float)
    if len(v) == 0:
        return NAN, NAN, 0
    return float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else NAN, len(v)


@dataclass(frozen=True)
class PairedTest:
    n: int  # songs where both systems have a value
    wins: int  # a > b
    losses: int
    ties: int
    median_diff: float  # a - b
    p: float  # two-sided Wilcoxon signed-rank; 1 when every pair ties
    effect: float  # matched-pairs rank-biserial correlation, -1..1 (> 0: a is larger)


def paired_test(a: Sequence[float], b: Sequence[float], eps: float = 1e-9) -> PairedTest:
    """Paired comparison of per-song values. Ties are dropped by the test (Wilcoxon's rule) but
    counted, since "no difference on most songs" is itself a result."""
    x, y = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    d = (x - y)[~(np.isnan(x) | np.isnan(y))]
    if len(d) == 0:
        return PairedTest(0, 0, 0, 0, NAN, NAN, NAN)
    d = np.where(np.abs(d) <= eps, 0.0, d)
    nz = d[d != 0]
    p = effect = NAN
    if len(nz) == 0:
        p, effect = 1.0, 0.0
    else:
        ranks = rankdata(np.abs(nz).round(9))
        effect = float((ranks[nz > 0].sum() - ranks[nz < 0].sum()) / ranks.sum())
        p = float(wilcoxon(nz.round(9)).pvalue)
    return PairedTest(
        n=len(d),
        wins=int((d > 0).sum()),
        losses=int((d < 0).sum()),
        ties=int((d == 0).sum()),
        median_diff=float(np.median(d)),
        p=p,
        effect=effect,
    )


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p values, in the input order; nan stays nan and is not counted."""
    out = [NAN] * len(p_values)
    order = sorted((p, i) for i, p in enumerate(p_values) if not math.isnan(p))
    worst = 0.0
    for k, (p, i) in enumerate(order):
        worst = max(worst, min(1.0, p * (len(order) - k)))
        out[i] = worst
    return out
