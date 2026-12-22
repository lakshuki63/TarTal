"""Capo search: arrange with every capo 0-7 and keep the lowest total cost.

The per-capo totals go into ``tab.summary.capo_costs`` (paper ablation "capo on/off", and the
agent's "why capo 2?"). Ties go to the lower capo. Runs one capo after another: each run is well
under the 2 s budget for a 4-minute song, so no process pool (it would also break determinism of
timing tests on Windows spawn start-up).

Sa-aligned capo (stage 6): on an Indian lead sheet the capo that makes an open E, A or D string
sound Sa (smallest such capo) gets ``sa_capo.bonus`` (configs/indian.yaml) off its total in the
comparison, so that open string can ring as the drone. A prior, not a rule: ``capo_costs`` keeps
the real totals.
"""

from __future__ import annotations

from collections.abc import Iterable

from tartal.hand.levels import LevelConfig
from tartal.indian.config import indian_config
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

from .arranger import arrange_with_capo
from .events import is_indian

CAPOS = tuple(range(8))
DRONE_OPEN_PCS = {"E": 4, "A": 9, "D": 2}  # open strings that can ring as Sa
_PC_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def sa_capo(sa_pc: int, capos: Iterable[int] = CAPOS) -> int | None:
    """Smallest capo that puts Sa on an open E, A or D string (None if none in ``capos``)."""
    for c in sorted(capos):
        if any((pc + c) % 12 == sa_pc for pc in DRONE_OPEN_PCS.values()):
            return c
    return None


def search_capo(
    ls: LeadSheet,
    profile: HandProfile,
    level: int,
    options: ArrangeOptions | None = None,
    capos: tuple[int, ...] = CAPOS,
    cfg: LevelConfig | None = None,
) -> tuple[int, TabIR, dict[int, float]]:
    """Best capo, its tab (with ``capo_costs`` and ``capo_auto`` set) and the cost per capo."""
    options = options or ArrangeOptions()
    if not capos:
        raise ValueError("no capo to try")
    tabs = {c: arrange_with_capo(ls, profile, level, options, c, cfg) for c in capos}
    costs = {c: t.summary.total_cost for c, t in tabs.items()}
    ranked = dict(costs)
    prior = None
    if options.indian_mode != "off" and is_indian(ls) and ls.tonic is not None:
        prior = sa_capo(ls.tonic.pc, capos)
        if prior is not None:
            ranked[prior] = costs[prior] - indian_config().sa_capo.bonus * abs(costs[prior])
    best = min(capos, key=lambda c: (ranked[c], c))
    tab = tabs[best]
    if prior is not None and best == prior and ls.tonic is not None:
        sa = _PC_NAMES[ls.tonic.pc]
        strings = [n for n, pc in DRONE_OPEN_PCS.items() if (pc + best) % 12 == ls.tonic.pc]
        tab.warnings.append(f"capo {best}: Sa ({sa}) on the open {'/'.join(strings)} string")
    tab.summary.capo_costs = dict(costs)
    tab.summary.capo_auto = True
    return best, tab, costs
