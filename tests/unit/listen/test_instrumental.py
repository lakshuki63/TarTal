"""Instrumental melody clean-up: register split, octave repair, beat repair and meter. CPU only."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from tartal.listen import beats as B
from tartal.listen.bass import top_line
from tartal.listen.instrumental import (
    fold_octaves,
    register_floor,
    repair_octaves,
    repair_vocal_octaves,
)
from tartal.listen.notes import RawNote

BAR = 1.2  # s: 3/8 bar with 16ths of 0.2 s (Für Elise-like)


def ev(rows):
    return np.array(rows, dtype=float).reshape(-1, 4)


def two_hands(n_bars: int = 8) -> np.ndarray:
    """Right hand 16ths (C5-E5, 72-76) that rest in the second half of odd bars, where the
    left hand plays an A2-E3-A3 arpeggio (45/52/57); the left hand also starts every bar."""
    rows = []
    rh = [76, 75, 76, 74, 72, 69]
    for b in range(n_bars):
        t0 = b * BAR
        rows.append([t0, t0 + 0.2, 45, 0.6])
        for k, m in enumerate(rh):
            if b % 2 and k >= 3:
                rows.append([t0 + 0.2 * k, t0 + 0.2 * k + 0.18, (45, 52, 57)[k - 3], 0.6])
            else:
                rows.append([t0 + 0.2 * k, t0 + 0.2 * k + 0.18, m, 0.6])
    return ev(rows)


def raw(midi):
    return [RawNote(0.25 * k, 0.25 * k + 0.2, m, 0.0, 0.8) for k, m in enumerate(midi)]


# --- register split ---


def test_register_floor_splits_two_hands_at_the_empty_band():
    assert register_floor(two_hands()) == 58


def test_register_floor_none_for_one_register():
    line = ev([[0.2 * k, 0.2 * k + 0.18, 64 + (k % 8), 0.6] for k in range(40)])
    assert register_floor(line) is None


def test_register_floor_needs_hands_an_octave_apart():
    # a gap of 3 semitones but the "hands" are only 6 apart: one melody, not two hands
    rows = [[0.2 * k, 0.2 * k + 0.18, (60, 61, 66, 67)[k % 4], 0.6] for k in range(40)]
    assert register_floor(ev(rows)) is None


def test_register_floor_prefers_compact_hands_over_an_even_split():
    # S02-like: left hand mostly A2/E3 with some A3 (57); the right hand mostly 69-76 with
    # some C4/E4 (60/64). An even split would cut under E3; the hands split under C4.
    lh = (45, 52, 52, 57, 45, 52, 40, 52)
    rh = (76, 75, 76, 71, 74, 72, 69, 60, 64, 69, 71, 64, 68, 71, 72, 76)
    rows = [[0.2 * k, 0.2 * k + 0.18, lh[k % 8], 0.6] for k in range(48)]
    rows += [[0.2 * k, 0.2 * k + 0.18, rh[k % 16], 0.6] for k in range(64)]
    assert register_floor(ev(rows)) == 58


def test_top_line_with_floor_never_takes_the_left_hand():
    events = two_hands()
    floor = register_floor(events)
    plain = [n.midi for n in top_line(events, 0.0, 99.0)]
    fixed = [n.midi for n in top_line(events, 0.0, 99.0, floor=floor)]
    assert min(plain) < 58  # the bug: the skyline dives into the left hand in the rests
    assert min(fixed) >= 69
    assert len(fixed) == 4 * 6 + 4 * 3  # every right-hand note kept, the rests stay rests


def test_top_line_with_floor_keeps_the_rest_as_a_rest():
    events = two_hands(2)
    out = top_line(events, 0.0, 99.0, floor=register_floor(events) or 58)
    # bar 2's right hand stops at 1.2 + 0.4 + 0.18 s: no note starts in its second half
    assert not [n for n in out if 1.75 < n.onset < 2.4]


# --- octave repair ---


def test_fold_octaves_repairs_single_slips():
    # S03-like: G6 / B5 / D6 in an E5-G5 line
    line = [76, 74, 76, 91, 79, 74, 71, 83, 71, 76, 86, 76]
    assert fold_octaves(line) == [76, 74, 76, 79, 79, 74, 71, 71, 71, 76, 74, 76]


def test_fold_octaves_keeps_real_leaps():
    assert fold_octaves([60, 64, 67, 72, 76, 79]) == [60, 64, 67, 72, 76, 79]  # arpeggio up
    assert fold_octaves([72, 60, 62, 64]) == [72, 60, 62, 64]  # first note: never folded
    assert fold_octaves([67, 72, 60, 62, 64]) == [67, 72, 60, 62, 64]  # one-way leaps
    assert fold_octaves([74, 93, 76]) == [74, 93, 76]  # folding lands too far: not a slip


def test_fold_octaves_edges_and_low_slips():
    assert fold_octaves([88, 76, 74]) == [88, 76, 74]
    assert fold_octaves([74, 76, 62]) == [74, 76, 62]
    assert fold_octaves([76, 62, 74]) == [76, 74, 74]
    assert fold_octaves([]) == [] and fold_octaves([70]) == [70]


def test_repair_octaves_keeps_timing_and_count():
    notes = raw([76, 74, 91, 79])
    out = repair_octaves(notes)
    assert [n.midi for n in out] == [76, 74, 79, 79]
    assert [(n.onset, n.offset) for n in out] == [(n.onset, n.offset) for n in notes]


def test_top_line_fold_turns_a_drop_into_a_fold():
    # 90 is > 12 from both neighbours: dropped without fold, folded to 78 with it
    events = ev([[0.0, 0.4, 74, 0.8], [0.4, 0.8, 90, 0.8], [0.8, 1.2, 77, 0.8]])
    assert [n.midi for n in top_line(events, 0.0, 9.0)] == [74, 77]
    assert [n.midi for n in top_line(events, 0.0, 9.0, fold=True)] == [74, 78, 77]


# --- beats and meter ---


def test_irregular_flags_missed_and_extra_beats():
    steady = np.arange(0, 20, 0.5)
    assert not B.irregular(steady)
    assert not B.irregular(steady + np.random.default_rng(0).normal(0, 0.01, len(steady)))
    broken = np.delete(steady, [5, 6, 12, 20, 27])
    broken = np.sort(np.append(broken, [8.2, 15.2]))
    assert B.irregular(broken)


@pytest.mark.parametrize(
    ("pulses", "bar_s", "bpb"),
    [(6, 1.2, 3), (6.4, 1.3, 3), (16, 2.0, 4), (8, 1.0, 2), (12, 1.5, 3), (4, 2.0, 4), (3, 1.5, 3)],
)
def test_meter_from_pulse(pulses, bar_s, bpb):
    assert B.meter_from_pulse(pulses, bar_s) == bpb


def test_meter_from_pulse_rejects_far_counts():
    assert B.meter_from_pulse(1.0, 2.0) is None


def test_pulses_per_bar_ignores_rubato():
    rng = np.random.default_rng(1)
    bars = np.cumsum(np.r_[0.0, rng.uniform(1.1, 1.6, 12)])  # bar lengths vary 45 %
    onsets = np.concatenate([a + (b - a) * np.arange(6) / 6 for a, b in itertools.pairwise(bars)])
    assert B.pulses_per_bar(onsets, bars) == pytest.approx(6.0)


def test_regularise_beats_rebuilds_3_8_from_downbeats_and_notes():
    rng = np.random.default_rng(2)
    bars = np.cumsum(np.r_[0.6, rng.uniform(1.1, 1.5, 15)])
    onsets = np.concatenate([a + (b - a) * np.arange(6) / 6 for a, b in itertools.pairwise(bars)])
    # Beat This!-like: an early pickup "downbeat", most bars with 0 or 1 inner beat
    down = np.r_[0.1, bars]
    beats_found = np.sort(np.r_[down, (bars[:-1:3] + bars[1::3]) / 2])
    out = B.regularise_beats(beats_found, down, onsets)
    assert out is not None
    beat_t, down_t, bpb = out
    assert bpb == 3
    np.testing.assert_allclose(down_t, bars)
    inside = beat_t[(beat_t >= bars[0]) & (beat_t < bars[-1])]
    assert len(inside) == 3 * (len(bars) - 1)
    assert np.all(np.diff(beat_t) > 0)
    built, n = B.build_beats(beat_t, down_t)
    assert n == 3
    assert [b.t for b in built if b.downbeat][: len(bars)] == pytest.approx(list(bars))


def test_regularise_beats_splits_a_missed_bar_line():
    bars = np.arange(0.0, 13.0, 1.2)
    down = np.delete(bars, 4)  # bar line at 4.8 s missed: a 2.4 s gap
    onsets = np.concatenate([a + 0.2 * np.arange(6) for a in bars])
    _beat_t, down_t, bpb = B.regularise_beats(down, down, onsets)
    np.testing.assert_allclose(down_t, bars)
    assert bpb == 3


def test_regularise_beats_uses_the_given_meter():
    bars = np.arange(0.0, 12.0, 1.2)
    onsets = np.concatenate([a + 0.2 * np.arange(6) for a in bars])
    _, _, bpb = B.regularise_beats(bars, bars, onsets, beats_per_bar=2)
    assert bpb == 2


def test_regularise_beats_needs_downbeats():
    assert B.regularise_beats([0, 1, 2], [0.0, 2.0], np.arange(0, 3, 0.2)) is None


def test_build_beats_override_ignores_conflicting_downbeats():
    beat_t = np.arange(0, 12, 0.5)
    down = beat_t[::2]  # tracker says 2 per bar
    built, bpb = B.build_beats(beat_t, down, beats_per_bar=3)
    assert bpb == 3
    assert [b.pos for b in built[:7]] == [0, 1, 2, 0, 1, 2, 0]


# --- sung melodies: only unsure octave slips ---


def sung(midi, conf, ornament=None):
    return [
        RawNote(0.25 * k, 0.25 * k + 0.2, m, 0.0, c, (ornament or {}).get(k))
        for k, (m, c) in enumerate(zip(midi, conf, strict=True))
    ]


def test_vocal_slip_folded_only_when_the_tracker_was_unsure():
    midi = [72, 60, 72]
    assert [n.midi for n in repair_vocal_octaves(sung(midi, [0.8, 0.1, 0.8]))] == [72, 72, 72]
    assert [n.midi for n in repair_vocal_octaves(sung(midi, [0.8, 0.6, 0.8]))] == midi
    # the golden clip's one candidate (confidence 0.34) stays
    golden = sung([66, 51, 62], [0.8, 0.34, 0.8])
    assert repair_vocal_octaves(golden) == golden


def test_vocal_slip_keeps_slides_and_their_targets():
    slide = {0: {"type": "slide", "to_midi": 60}}
    notes = sung([72, 60, 72], [0.8, 0.1, 0.8], slide)
    assert repair_vocal_octaves(notes) == notes


# --- missing beats ---


def test_fill_missing_beats_leaves_a_regular_grid_alone():
    b = np.cumsum([0.0] + [0.5, 0.52, 0.48, 0.5, 0.61, 0.5] * 4)
    filled, added = B.fill_missing_beats(b)
    assert added == 0 and np.array_equal(filled, b)


def test_fill_missing_beats_splits_a_hole_evenly_and_keeps_detected_beats():
    b = np.concatenate([np.arange(0, 5.1, 0.5), np.arange(16.2, 22, 0.5)])  # 11.2 s hole
    filled, added = B.fill_missing_beats(b)
    assert added == 21 and set(b) <= set(filled)
    assert np.diff(filled).max() < 0.55


def test_half_speed_stretch_gets_its_beats_and_bar_lines_back():
    fast = np.arange(0.0, 16.0, 0.5)
    slow = np.arange(16.0, 24.1, 1.0)  # tracked at half speed: one downbeat per two real bars
    down = np.concatenate([fast[::4], slow[::4]])
    filled, _ = B.fill_missing_beats(np.concatenate([fast, slow]))
    beats, bpb = B.build_beats(filled, down)
    assert bpb == 4
    assert [b.t for b in beats if b.downbeat] == pytest.approx(np.arange(0.0, 24.1, 2.0))
