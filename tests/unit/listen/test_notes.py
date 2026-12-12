"""Note segmentation on synthetic f0 tracks (10 ms hop)."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from tartal.listen.notes import quantise_notes, segment_notes

HOP = 0.01


def hz(midi, cents=0.0):
    return 440.0 * 2.0 ** ((midi + cents / 100 - 69) / 12)


def track(*parts):
    """parts: (midi or None, seconds[, cents]) -> (f0, conf)."""
    f0 = []
    for p in parts:
        midi, secs = p[0], p[1]
        cents = p[2] if len(p) > 2 else 0.0
        n = round(secs / HOP)
        f0 += [0.0 if midi is None else hz(midi, cents)] * n
    f0 = np.array(f0)
    return f0, np.where(f0 > 0, 0.9, 0.0)


def test_steps_give_one_note_each():
    f0, conf = track((60, 0.3), (62, 0.3), (64, 0.3), (65, 0.3))
    notes = segment_notes(f0, conf)
    assert [n.midi for n in notes] == [60, 62, 64, 65]
    assert notes[0].onset == pytest.approx(0.0)
    assert notes[1].onset == pytest.approx(0.3, abs=0.02)
    assert notes[-1].offset == pytest.approx(1.2, abs=0.02)


def test_cents_residual():
    f0, conf = track((60, 0.3, -20.0), (67, 0.3, 30.0))
    notes = segment_notes(f0, conf)
    assert [n.midi for n in notes] == [60, 67]
    assert notes[0].cents == pytest.approx(-20.0, abs=1.0)
    assert notes[1].cents == pytest.approx(30.0, abs=1.0)


def test_small_wobble_does_not_split_but_a_semitone_does():
    f0, conf = track((60, 0.2), (60, 0.2, 40.0), (61, 0.2))
    notes = segment_notes(f0, conf)
    assert [n.midi for n in notes] == [60, 61]


def test_unvoiced_gap_splits_repeated_note():
    f0, conf = track((60, 0.3), (None, 0.1), (60, 0.3))
    notes = segment_notes(f0, conf)
    assert [n.midi for n in notes] == [60, 60]
    assert notes[1].onset == pytest.approx(0.4, abs=0.02)


def test_short_blips_dropped():
    f0, conf = track((60, 0.3), (72, 0.03), (60, 0.3))
    notes = segment_notes(f0, conf)
    assert all(n.midi == 60 for n in notes)
    assert all(n.offset - n.onset >= 0.06 for n in notes)


def test_isolated_octave_glitch_is_filtered():
    f0, conf = track((60, 0.4))
    f0[20] = hz(72)
    assert [n.midi for n in segment_notes(f0, conf)] == [60]


def test_sine_sweep_is_cut_into_rising_notes():
    # one octave up over 1.2 s: notes must rise monotonically and span the octave
    t = np.arange(0, 1.2, HOP)
    f0 = hz(60) * 2 ** (t / 1.2)
    notes = segment_notes(f0, np.full_like(f0, 0.9))
    midis = [n.midi for n in notes]
    assert len(notes) >= 6
    assert midis == sorted(midis)
    assert midis[0] in (60, 61) and midis[-1] in (71, 72)


def test_sweep_then_steps():
    t = np.arange(0, 0.5, HOP)
    sweep = hz(55) * 2 ** (5 / 12 * t / 0.5)  # G3 up to C4
    steady, _ = track((60, 0.4), (64, 0.4))
    f0 = np.concatenate([sweep, steady])
    notes = segment_notes(f0, np.where(f0 > 0, 0.9, 0.0))
    assert [n.midi for n in notes][-2:] == [60, 64]
    assert notes[-1].onset == pytest.approx(0.9, abs=0.03)


def test_output_sorted_and_monophonic():
    f0, conf = track((60, 0.2), (None, 0.05), (62, 0.2), (63, 0.2), (None, 0.2), (59, 0.3))
    notes = segment_notes(f0, conf)
    for a, b in itertools.pairwise(notes):
        assert a.onset < b.onset
        assert a.offset <= b.onset + 1e-9


def test_confidence_is_mean_of_frames():
    f0, _ = track((60, 0.3))
    notes = segment_notes(f0, np.full_like(f0, 0.5))
    assert notes[0].conf == pytest.approx(0.5)


def test_quantise_to_drifting_grid():
    beats = np.array([0.0, 0.5, 0.95, 1.35, 1.7, 2.0])
    f0, conf = track((60, 0.5), (62, 0.45), (64, 0.4))
    notes = quantise_notes(segment_notes(f0, conf), beats, subdiv=4)
    assert [(n.slot, n.dur_slots, n.midi) for n in notes] == [(0, 4, 60), (4, 4, 62), (8, 4, 64)]
    assert [n.id for n in notes] == [0, 1, 2]


def test_quantise_drops_notes_before_the_grid_and_merges_same_slot():
    beats = np.array([1.0, 2.0, 3.0])
    f0, conf = track((60, 0.5), (62, 1.0), (64, 0.05 + 0.03), (65, 0.9))
    raw = segment_notes(f0, conf)
    notes = quantise_notes(raw, beats)
    assert notes[0].slot >= 0
    assert all(n.midi != 60 for n in notes)
    slots = [n.slot for n in notes]
    assert slots == sorted(set(slots))
