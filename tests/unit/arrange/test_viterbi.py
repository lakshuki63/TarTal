from __future__ import annotations

import itertools

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tartal.arrange.viterbi import viterbi


def _brute(local: list[np.ndarray], trans: list[np.ndarray]) -> float:
    best = np.inf
    for path in itertools.product(*(range(len(c)) for c in local)):
        cost = sum(local[t][k] for t, k in enumerate(path))
        cost += sum(trans[t][path[t - 1], path[t]] for t in range(1, len(path)))
        best = min(best, cost)
    return float(best)


def _path_cost(path: list[int], local: list[np.ndarray], trans: list[np.ndarray]) -> float:
    cost = sum(local[t][k] for t, k in enumerate(path))
    return float(cost + sum(trans[t][path[t - 1], path[t]] for t in range(1, len(path))))


def test_three_step_toy_known_optimum() -> None:
    # Locally greedy picks 0 at every step (cost 0+0+0) but the jumps cost 10 each;
    # staying on candidate 1 costs 1+1+1 with free transitions -> optimum [1, 1, 1], cost 3.
    local = [np.array([0.0, 1.0]), np.array([0.0, 1.0]), np.array([0.0, 1.0])]
    jump = np.array([[10.0, 10.0], [10.0, 0.0]])
    path, cost = viterbi(local, lambda t, back: jump)
    assert path == [1, 1, 1]
    assert cost == pytest.approx(3.0)


def test_single_step_and_empty() -> None:
    assert viterbi([np.array([3.0, 1.0, 2.0])], lambda t, b: np.zeros((0, 0))) == ([1], 1.0)
    assert viterbi([], lambda t, b: np.zeros((0, 0))) == ([], 0.0)


def test_ties_go_to_lowest_index() -> None:
    local = [np.zeros(3), np.zeros(3)]
    path, _ = viterbi(local, lambda t, b: np.zeros((3, 3)))
    assert path == [0, 0]


def test_bad_shapes_rejected() -> None:
    with pytest.raises(ValueError):
        viterbi([np.array([]), np.array([1.0])], lambda t, b: np.zeros((0, 1)))
    with pytest.raises(ValueError):
        viterbi([np.zeros(2), np.zeros(3)], lambda t, b: np.zeros((3, 2)))


def test_back_pointers_are_passed() -> None:
    seen: list[np.ndarray | None] = []

    def trans(t: int, back: np.ndarray | None) -> np.ndarray:
        seen.append(back)
        return np.zeros((2, 2))

    viterbi([np.zeros(2)] * 3, trans)
    assert seen[0] is None
    assert seen[1] is not None and seen[1].shape == (2,)


@pytest.mark.parametrize("seed", range(200))
def test_matches_brute_force_on_random_problems(seed: int) -> None:
    rng = np.random.default_rng(seed)
    T = int(rng.integers(1, 7))
    ks = rng.integers(1, 6, size=T)
    local = [rng.random(k) * 5 for k in ks]
    trans = [np.zeros((1, 1))] + [rng.random((ks[t - 1], ks[t])) * 5 for t in range(1, T)]
    path, cost = viterbi(local, lambda t, back: trans[t])
    assert cost == pytest.approx(_brute(local, trans))
    assert _path_cost(path, local, trans) == pytest.approx(cost)


@settings(max_examples=100, deadline=None)
@given(st.data())
def test_matches_brute_force_hypothesis(data: st.DataObject) -> None:
    T = data.draw(st.integers(1, 5))
    ks = [data.draw(st.integers(1, 4)) for _ in range(T)]
    num = st.floats(0, 10, allow_nan=False)
    local = [np.array(data.draw(st.lists(num, min_size=k, max_size=k))) for k in ks]
    trans = [np.zeros((1, 1))]
    for t in range(1, T):
        flat = data.draw(st.lists(num, min_size=ks[t - 1] * ks[t], max_size=ks[t - 1] * ks[t]))
        trans.append(np.array(flat).reshape(ks[t - 1], ks[t]))
    path, cost = viterbi(local, lambda t, back: trans[t])
    assert cost == pytest.approx(_brute(local, trans), abs=1e-9)
    assert _path_cost(path, local, trans) == pytest.approx(cost, abs=1e-9)
