from __future__ import annotations

import numpy as np
import pytest

from tartal.listen.beats import build_beats
from tartal.listen.grid import n_slots, time_to_slot


def _accelerating_beats(n=33, bpm0=90.0, bpm1=110.0):
    periods = 60.0 / np.linspace(bpm0, bpm1, n - 1)
    return np.concatenate([[0.5], 0.5 + np.cumsum(periods)])


def test_slots_exact_on_beats_with_tempo_drift():
    beats = _accelerating_beats()
    slots = time_to_slot(beats, beats, subdiv=4)
    np.testing.assert_array_equal(slots, 4 * np.arange(len(beats)))


def test_slots_halfway_between_drifting_beats():
    beats = _accelerating_beats()
    mids = (beats[:-1] + beats[1:]) / 2
    np.testing.assert_array_equal(time_to_slot(mids, beats), 4 * np.arange(len(mids)) + 2)


def test_constant_tempo_would_be_wrong_here():
    # Sanity: with a constant beat period the last beat lands several slots away.
    beats = _accelerating_beats()
    naive = round((beats[-1] - beats[0]) / np.diff(beats)[0] * 4)
    assert abs(naive - 4 * (len(beats) - 1)) >= 4


def test_extrapolates_before_first_and_after_last_beat():
    beats = np.array([1.0, 1.5, 2.0, 2.5])  # 0.5 s period
    assert time_to_slot(np.array([0.75]), beats)[0] == -2
    assert time_to_slot(np.array([3.0]), beats)[0] == 16
    assert time_to_slot(np.array([3.125]), beats)[0] == 17


def test_scalar_input():
    beats = np.array([0.0, 1.0, 2.0])
    assert time_to_slot(0.5, beats) == 2


def test_n_slots_covers_the_audio():
    beats = np.array([0.0, 0.5, 1.0, 1.5])
    assert n_slots(2.0, beats) == 16


def test_build_beats_bars_and_meter():
    beat_t = np.arange(0, 6.0, 0.5)  # 12 beats
    down_t = beat_t[::3]  # 3/4
    beats, bpb = build_beats(beat_t, down_t)
    assert bpb == 3
    assert beats[0].downbeat and beats[0].t == 0.0
    assert [b.pos for b in beats[:6]] == [0, 1, 2, 0, 1, 2]
    assert [b.bar for b in beats[:6]] == [0, 0, 0, 1, 1, 1]
    assert [b.i for b in beats] == list(range(12))


def test_build_beats_grid_starts_at_a_downbeat():
    # 2 pickup beats, then 4/4 bars: the pickup is dropped so slot 0 is a downbeat.
    beat_t = np.arange(0, 10.0, 0.5)
    down_t = beat_t[2::4]
    beats, bpb = build_beats(beat_t, down_t)
    assert bpb == 4
    assert beats[0].t == pytest.approx(1.0)
    assert beats[0].downbeat


def test_build_beats_steps_back_whole_bars_when_downbeats_start_late():
    beat_t = np.arange(0, 10.0, 0.5)
    down_t = beat_t[9::4]  # first detected downbeat is 9 beats in
    beats, _ = build_beats(beat_t, down_t)
    assert beats[0].t == pytest.approx(0.5)  # 9 - 2 * 4 = beat 1
    assert beats[0].downbeat and beats[4].downbeat


def test_build_beats_without_downbeats_assumes_4_4():
    beats, bpb = build_beats(np.arange(0, 4.0, 0.5), np.array([]))
    assert bpb == 4
    assert [b.bar for b in beats] == [0, 0, 0, 0, 1, 1, 1, 1]
