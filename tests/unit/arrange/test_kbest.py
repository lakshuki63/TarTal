from __future__ import annotations

import itertools
import time

import numpy as np
import pytest

from tartal.arrange.arranger import alternatives, arrange
from tartal.arrange.kbest import kbest_viterbi
from tartal.arrange.synthetic import tile_leadsheet
from tartal.arrange.viterbi import viterbi
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.schema import ArrangeOptions, HandProfile


def _plain(trans):
    """Path-independent transition matrices as a k-best transition (group = candidate)."""
    return lambda t, cand, parent: (trans[t], cand)


def _random_problem(seed: int, integer: bool = False):
    rng = np.random.default_rng(seed)
    T = int(rng.integers(1, 6))
    ks = rng.integers(1, 5, size=T)

    def draw(shape):
        return rng.integers(0, 3, shape).astype(float) if integer else rng.random(shape) * 5

    local = [draw(k) for k in ks]
    trans = [np.zeros((1, 1))] + [draw((ks[t - 1], ks[t])) for t in range(1, T)]
    return local, trans


def _all_paths(local, trans):
    out = []
    for path in itertools.product(*(range(len(c)) for c in local)):
        cost = sum(local[t][i] for t, i in enumerate(path))
        cost += sum(trans[t][path[t - 1], path[t]] for t in range(1, len(path)))
        out.append((float(cost), list(path)))
    return sorted(out)


@pytest.mark.parametrize("integer", [False, True])  # integer costs: many ties
@pytest.mark.parametrize("seed", range(100))
def test_five_best_match_brute_force(seed, integer) -> None:
    local, trans = _random_problem(seed, integer)
    truth = _all_paths(local, trans)
    got = kbest_viterbi(local, _plain(trans), k=5)
    assert len(got) == min(5, len(truth))
    assert [c for _, c in got] == pytest.approx([c for c, _ in truth[:5]])
    costs = {tuple(p): c for c, p in truth}
    assert all(costs[tuple(p)] == pytest.approx(c) for p, c in got)  # each cost is its path's
    assert len({tuple(p) for p, _ in got}) == len(got)
    assert all(a[1] <= b[1] + 1e-9 for a, b in itertools.pairwise(got))
    path, cost = viterbi(local, lambda t, back: trans[t])
    assert got[0][0] == path and got[0][1] == pytest.approx(cost)


def test_fewer_paths_than_k_empty_and_bad_input() -> None:
    got = kbest_viterbi([np.array([1.0, 0.0])], _plain([None]), k=20)
    assert got == [([1], 0.0), ([0], 1.0)]
    assert kbest_viterbi([], _plain([]), k=3) == [([], 0.0)]
    with pytest.raises(ValueError):
        kbest_viterbi([np.zeros(2)], _plain([None]), k=0)
    with pytest.raises(ValueError):
        kbest_viterbi([np.zeros(2), np.zeros(0)], _plain([None, np.zeros((2, 0))]))


def test_grouping_does_not_change_the_result() -> None:
    # candidates 0 and 1 of every step have the same future: one group, same answer
    rng = np.random.default_rng(3)
    local = [rng.random(4) for _ in range(5)]
    trans = [rng.random((4, 4)) for _ in range(5)]
    for m in trans:
        m[1] = m[0]
    merged = kbest_viterbi(
        local, lambda t, cand, parent: (trans[t][[0, 2, 3]], np.array([0, 0, 1, 2])[cand]), k=7
    )
    plain = kbest_viterbi(local, _plain(trans), k=7)
    assert [p for p, _ in merged] == [p for p, _ in plain]


# --- in the arranger --------------------------------------------------------------------------


def _notes(tab, skip=None):
    return [
        (e.slot, [(n.string, n.fret) for n in e.notes])
        for b in tab.bars
        if b.section != skip
        for e in b.events
    ]


@pytest.mark.parametrize("level", [1, 3, 5])
def test_alternatives_change_one_section_and_keep_the_rules(song, level) -> None:
    profile, options = HandProfile(), ArrangeOptions(capo=2, k_best=20)
    tabs = list(alternatives(song, profile, level, options, section="P2"))
    assert tabs[0] == arrange(song, profile, level, options)
    assert 1 < len(tabs) <= 21
    outside = _notes(tabs[0], skip="P2")
    seen = set()
    for tab in tabs:
        assert _notes(tab, skip="P2") == outside
        seen.add(str(_notes(tab)))
        for e in (e for b in tab.bars for e in b.events):
            melody = next(((n.string, n.fret) for n in e.notes if n.role == "melody"), None)
            notes = [(n.string, n.fret) for n in e.notes]
            assert check(notes, tab.capo, profile, level_config(level), melody) == []
    assert len(seen) == len(tabs)
    costs = [t.summary.total_cost for t in tabs[1:]]
    assert costs == sorted(costs)


def test_alternatives_total_is_the_sum_of_the_event_costs(song) -> None:
    # the total is the whole song's, joins included: event costs minus the legato bonuses
    options = ArrangeOptions(capo=0, k_best=5)
    tabs = list(alternatives(song, HandProfile(), 3, options, section="P2"))
    gaps = []
    for tab in tabs:
        events = [e for b in tab.bars for e in b.events]
        strings = [next((n.string for n in e.notes if n.role == "melody"), 0) for e in events]
        legato = sum(a == b > 0 for a, b in itertools.pairwise(strings))
        parts = sum(e.cost.phys + e.cost.music + e.cost.move for e in events) - 0.05 * legato
        gaps.append(tab.summary.total_cost - parts)
    # left over: silent events (not written to the tab) and the register cost, never negative
    assert min(gaps) > -0.01


def test_alternatives_auto_capo_and_unknown_section(song) -> None:
    tabs = list(alternatives(song, HandProfile(), 1, section="P1", k=2))
    assert tabs[0] == arrange(song, HandProfile(), 1)
    assert len({t.capo for t in tabs}) == 1
    assert all(t.summary.capo_auto and t.summary.capo_costs for t in tabs)
    with pytest.raises(ValueError, match="unknown section"):
        next(alternatives(song, HandProfile(), 1, section="P99"))


@pytest.mark.slow
@pytest.mark.parametrize("level", [1, 3, 5])
def test_twenty_best_of_four_minutes_under_five_seconds(song, level) -> None:
    long = tile_leadsheet(song)
    profile, options = HandProfile(), ArrangeOptions(capo=0, k_best=20)
    arrange(long, profile, level, options)  # warm caches
    t = time.perf_counter()
    found = alternatives(long, profile, level, options)
    first, second = next(found), next(found)  # Viterbi + 20-best search + two tabs built
    elapsed = time.perf_counter() - t
    assert _notes(first) != _notes(second)
    assert len(list(found)) == 19
    assert elapsed < 5.0, f"level {level}: {elapsed:.2f} s"
