"""The k cheapest paths through per-step candidate lists (list Viterbi).

Every candidate keeps its ``k`` best distinct histories ("entries": accumulated cost, candidate,
parent entry) instead of one, so each entry can carry its own path state (e.g. the hand frame).

``trans(t, cand, parent)`` describes the entries of step ``t-1``: ``cand[i]`` is entry ``i``'s
candidate and ``parent[i]`` its parent among the entries of step ``t-2`` (``None`` at ``t = 1``,
where entry ``i`` is candidate ``i``). It returns ``(cost, group)``: a ``G x K_t`` cost matrix and,
per entry, the row it uses. Entries of one group must have the same future (same costs from here
on), so only the ``k`` cheapest of a group are expanded; this prunes work, never a result.

Exact when a path's cost is the sum of its steps' local and transition costs and the transition
depends only on the group. If the group carries path state, the ranking is exact for the kept
entries, but a dropped, dearer history of the same candidate could have been cheaper later on.
Ties go to the lowest entry index, so results are deterministic and the first path equals
``viterbi.viterbi`` when the costs do not depend on path state.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt

from .viterbi import FloatArray, IntArray

KBestTransFn = Callable[[int, IntArray, IntArray | None], tuple[FloatArray, IntArray]]


def _cheapest_per_group(acc: FloatArray, group: IntArray, k: int) -> IntArray:
    """Indices (ascending) of the ``k`` cheapest entries of every group."""
    order = np.lexsort((np.arange(acc.size), acc, group))
    g = group[order]
    starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
    rank: IntArray = np.arange(g.size) - np.repeat(starts, np.diff(np.r_[starts, g.size]))
    return np.sort(order[rank < k]).astype(np.int64)


def kbest_viterbi(
    local: Sequence[npt.ArrayLike], trans: KBestTransFn, k: int = 20
) -> list[tuple[list[int], float]]:
    """Up to ``k`` distinct ``(candidate per step, total cost)`` paths, cheapest first."""
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    if not local:
        return [([], 0.0)]
    costs = [np.asarray(c, dtype=np.float64) for c in local]
    for t, step in enumerate(costs):
        if step.ndim != 1 or step.size == 0:
            raise ValueError(f"step {t}: need a non-empty 1-D cost array, got shape {step.shape}")
    acc = costs[0].copy()
    cand = np.arange(acc.size, dtype=np.int64)
    parent: IntArray | None = None
    steps: list[tuple[IntArray, IntArray | None]] = [(cand, None)]
    for t in range(1, len(costs)):
        m, group = trans(t, cand, parent)
        size = costs[t].size
        if m.ndim != 2 or m.shape[1] != size or group.shape != acc.shape:
            raise ValueError(f"step {t}: bad transition shapes {m.shape}, {group.shape}")
        keep = _cheapest_per_group(acc, group, k)
        total = acc[keep][:, None] + m[group[keep]]
        n = min(k, keep.size)
        order = np.argsort(total, axis=0, kind="stable")[:n]
        parent = keep[order].T.ravel()
        cand = np.repeat(np.arange(size, dtype=np.int64), n)
        acc = np.take_along_axis(total, order, axis=0).T.ravel() + costs[t][cand]
        steps.append((cand, parent))
    out = []
    for last in np.argsort(acc, kind="stable")[:k]:
        path, i = [], int(last)
        for c, p in reversed(steps):
            path.append(int(c[i]))
            i = int(p[i]) if p is not None else i
        out.append((path[::-1], float(acc[last])))
    return out
