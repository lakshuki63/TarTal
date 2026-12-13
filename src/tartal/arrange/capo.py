"""Capo search: arrange with every capo 0-7 and keep the lowest total cost.

The per-capo totals go into ``tab.summary.capo_costs`` (paper ablation "capo on/off", and the
agent's "why capo 2?"). Ties go to the lower capo. Runs one capo after another: each run is well
under the 2 s budget for a 4-minute song, so no process pool (it would also break determinism of
timing tests on Windows spawn start-up).
"""

from __future__ import annotations

from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

from .arranger import arrange_with_capo

CAPOS = tuple(range(8))


def search_capo(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    options: ArrangeOptions | None = None,
    capos: tuple[int, ...] = CAPOS,
) -> tuple[int, TabIR, dict[int, float]]:
    """Best capo, its tab (with ``capo_costs`` and ``capo_auto`` set) and the cost per capo."""
    options = options or ArrangeOptions()
    if not capos:
        raise ValueError("no capo to try")
    tabs = {c: arrange_with_capo(ls, profile, level, options, c) for c in capos}
    costs = {c: t.summary.total_cost for c, t in tabs.items()}
    best = min(capos, key=lambda c: (costs[c], c))
    tab = tabs[best]
    tab.summary.capo_costs = dict(costs)
    tab.summary.capo_auto = True
    return best, tab, costs
