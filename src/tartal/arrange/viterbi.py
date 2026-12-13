"""Min-cost path through per-step candidate lists (vectorised Viterbi).

``local[t]`` holds the local cost of each candidate at step ``t`` (shape ``K_t``).
``trans(t, back)`` returns the ``K_{t-1} x K_t`` transition-cost matrix into step ``t``;
``back`` is the back-pointer array of step ``t-1`` (``None`` for ``t = 1``), so a caller can carry
path state (e.g. the hand position of the last fretted event) along each candidate's best
predecessor. With a ``trans`` that ignores ``back`` this is exact Viterbi. Ties go to the lowest
index, so results are deterministic.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
TransFn = Callable[[int, IntArray | None], FloatArray]


def viterbi(local: Sequence[npt.ArrayLike], trans: TransFn) -> tuple[list[int], float]:
    """Return (chosen index per step, total cost) of the cheapest path."""
    if not local:
        return [], 0.0
    costs = [np.asarray(c, dtype=np.float64) for c in local]
    for t, c in enumerate(costs):
        if c.ndim != 1 or c.size == 0:
            raise ValueError(f"step {t}: need a non-empty 1-D cost array, got shape {c.shape}")
    acc = costs[0].copy()
    backs: list[IntArray] = []
    for t in range(1, len(costs)):
        m = np.asarray(trans(t, backs[-1] if backs else None), dtype=np.float64)
        if m.shape != (acc.size, costs[t].size):
            raise ValueError(f"step {t}: trans shape {m.shape} != {(acc.size, costs[t].size)}")
        total = acc[:, None] + m
        back = np.argmin(total, axis=0).astype(np.int64)
        acc = total[back, np.arange(costs[t].size)] + costs[t]
        backs.append(back)
    last = int(np.argmin(acc))
    path = [last]
    for back in reversed(backs):
        path.append(int(back[path[-1]]))
    path.reverse()
    return path, float(acc[last])
