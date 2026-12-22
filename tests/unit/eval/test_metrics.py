"""The six evaluation metrics on tiny tabs whose answers are worked out by hand.

Time base (conftest): 60 bpm, slot = 0.25 s. Tuning E A D G B E; string 1 = high E (64).
"""

from __future__ import annotations

import math

import pytest

from tartal.eval import metrics
from tartal.eval.notes import tab_notes, top_voice
from tartal.hand.geometry import fret_pos_mm

MELODY = [(0, 4, 60), (4, 4, 62), (8, 4, 64), (12, 4, 65)]  # C D E F, one beat each
# The same notes on the fretboard: C = B string fret 1, D = B fret 3, E = open high E, F = E fret 1
AS_TAB = [(0, 4, [(2, 1, "melody")]), (4, 4, [(2, 3, "melody")]), (8, 4, [(1, 0, "melody")])]
F_EVENT = (12, 4, [(1, 1, "melody")])


# --- tab -> notes -----------------------------------------------------------------------------


def test_tab_notes_times_follow_slots(tab_of):
    tab = tab_of([(4, 2, [(2, 1, "melody"), (5, 0, "bass")])])
    notes = tab_notes(tab)
    assert [(n.onset, n.offset, n.midi) for n in notes] == [(1.0, 1.5, 45), (1.0, 1.5, 60)]


def test_top_voice_is_the_highest_note_per_event(tab_of):
    tab = tab_of([(0, 4, [(6, 0, "bass"), (3, 0, "harmony"), (2, 1, "melody")])])
    assert [n.midi for n in top_voice(tab)] == [60]


# --- 1. melody accuracy -----------------------------------------------------------------------


def test_melody_exact_tab_scores_one(tab_of, ls_of):
    r = metrics.melody_accuracy(tab_of([*AS_TAB, F_EVENT]), ls_of(MELODY))
    assert r == {"raw_pitch": 1.0, "raw_chroma": 1.0}


def test_melody_octave_up_counts_for_chroma_only(tab_of, ls_of):
    up = [(0, 4, [(1, 8, "melody")]), (4, 4, [(1, 10, "melody")]), (8, 4, [(1, 12, "melody")])]
    up.append((12, 4, [(1, 13, "melody")]))
    r = metrics.melody_accuracy(tab_of(up), ls_of(MELODY))
    assert r == {"raw_pitch": 0.0, "raw_chroma": 1.0}


def test_melody_one_wrong_note_in_four(tab_of, ls_of):
    wrong_g = (12, 4, [(1, 3, "melody")])  # G instead of F
    r = metrics.melody_accuracy(tab_of([*AS_TAB, wrong_g]), ls_of(MELODY))
    assert r == {"raw_pitch": 0.75, "raw_chroma": 0.75}


def test_melody_missing_note_counts_as_wrong(tab_of, ls_of):
    r = metrics.melody_accuracy(tab_of(AS_TAB), ls_of(MELODY))
    assert r["raw_pitch"] == 0.75


def test_melody_accompaniment_below_does_not_matter(tab_of, ls_of):
    with_bass = [(s, d, [*n, (6, 0, "bass")]) for s, d, n in [*AS_TAB, F_EVENT]]
    assert metrics.melody_accuracy(tab_of(with_bass), ls_of(MELODY))["raw_pitch"] == 1.0


def test_melody_cut_short_notes_lose_frames_but_not_notes(tab_of, ls_of):
    # every note written half as long (a bass event cuts it): half the frames silent
    halves = [(s, 2, n) for s, _, n in [*AS_TAB, F_EVENT]]
    halves += [(s + 2, 2, [(5, 0, "bass")]) for s, _, _ in [*AS_TAB, F_EVENT]]
    tab, ls = tab_of(halves), ls_of(MELODY)
    # the open-A bass events are the top voice of their own events: wrong pitch and pitch class
    assert metrics.melody_accuracy(tab, ls) == {"raw_pitch": 0.5, "raw_chroma": 0.5}
    assert metrics.melody_note_accuracy(tab, ls) == {"note_pitch": 1.0, "note_chroma": 1.0}


def test_melody_note_accuracy_octave_and_missing(tab_of, ls_of):
    up_c = [(0, 4, [(1, 8, "melody")]), *AS_TAB[1:]]  # C an octave up, F missing
    r = metrics.melody_note_accuracy(tab_of(up_c), ls_of(MELODY))
    assert r == {"note_pitch": 0.5, "note_chroma": 0.75}


def test_melody_empty_lead_sheet_is_nan(tab_of, ls_of):
    r = metrics.melody_accuracy(tab_of(AS_TAB), ls_of([]))
    assert math.isnan(r["raw_pitch"]) and math.isnan(r["raw_chroma"])


# --- 2. chord coverage ------------------------------------------------------------------------

C_MAJ = (0, 8, "C:maj", 0, "maj", 0.9)  # beats 0 and 1


def test_chord_root_and_third_covered_root_and_fifth_not(tab_of, ls_of):
    tab = tab_of(
        [
            (0, 4, [(2, 1, "harmony"), (1, 0, "melody")]),  # C + E -> covered
            (4, 4, [(2, 1, "harmony"), (1, 3, "melody")]),  # C + G -> no third
        ]
    )
    assert metrics.chord_coverage(tab, ls_of(chords=[C_MAJ])) == 0.5


def test_chord_note_still_sounding_on_the_next_beat_counts(tab_of, ls_of):
    tab = tab_of([(0, 8, [(2, 1, "harmony"), (1, 0, "melody")])])  # one event over both beats
    assert metrics.chord_coverage(tab, ls_of(chords=[C_MAJ])) == 1.0


def test_chord_low_confidence_and_no_chord_beats_are_not_counted(tab_of, ls_of):
    chords = [
        C_MAJ,
        (8, 4, "A:min", 9, "min", 0.40),  # below 0.45: not chord-bearing
        (12, 4, "N", None, "N", 0.9),
    ]
    tab = tab_of([(0, 8, [(2, 1, "harmony"), (1, 0, "melody")])])
    assert metrics.chord_coverage(tab, ls_of(chords=chords)) == 1.0


def test_chord_minor_needs_the_minor_third(tab_of, ls_of):
    a_min = [(0, 4, "A:min", 9, "min", 0.9)]
    with_c = tab_of([(0, 4, [(5, 0, "bass"), (2, 1, "melody")])])  # A + C
    with_c_sharp = tab_of([(0, 4, [(5, 0, "bass"), (2, 2, "melody")])])  # A + C#
    assert metrics.chord_coverage(with_c, ls_of(chords=a_min)) == 1.0
    assert metrics.chord_coverage(with_c_sharp, ls_of(chords=a_min)) == 0.0


def test_chord_without_third_needs_only_the_root(tab_of, ls_of):
    power = [(0, 4, "C:5", 0, "5", 0.9)]
    assert metrics.chord_coverage(tab_of([(0, 4, [(2, 1, "melody")])]), ls_of(chords=power)) == 1.0


def test_chord_silent_beat_is_not_covered(tab_of, ls_of):
    tab = tab_of([(0, 4, [(2, 1, "harmony"), (1, 0, "melody")])])  # beat 1 silent
    assert metrics.chord_coverage(tab, ls_of(chords=[C_MAJ])) == 0.5


def test_chord_no_chord_bearing_beats_is_nan(tab_of, ls_of):
    assert math.isnan(metrics.chord_coverage(tab_of(AS_TAB), ls_of(MELODY)))


# --- 3. reach rate ----------------------------------------------------------------------------

# Scale 650 mm: frets 1-5 = 126.6 mm, frets 2-5 = 92.1 mm, frets 12-16 = 67.0 mm
REACH = [
    (0, 4, [(6, 1, "bass"), (1, 5, "melody")]),
    (4, 4, [(6, 2, "bass"), (1, 5, "melody")]),
    (8, 4, [(6, 12, "bass"), (1, 16, "melody")]),
    (12, 4, [(6, 0, "bass"), (1, 15, "melody")]),  # one fretted note: not a shape
]


def test_reference_spans():
    assert fret_pos_mm(5, 650) - fret_pos_mm(1, 650) == pytest.approx(126.6, abs=0.1)
    assert fret_pos_mm(5, 650) - fret_pos_mm(2, 650) == pytest.approx(92.1, abs=0.1)
    assert fret_pos_mm(16, 650) - fret_pos_mm(12, 650) == pytest.approx(67.0, abs=0.1)


def test_reach_rate_per_span(tab_of):
    r = metrics.reach_rate(tab_of(REACH, scale=650.0))
    assert r == pytest.approx({80.0: 1 / 3, 100.0: 2 / 3, 120.0: 2 / 3}, abs=1e-4)


def test_reach_rate_uses_absolute_frets_with_capo(tab_of):
    # capo 7, relative frets 5-9 = absolute 12-16 = 67.0 mm; without the capo it would be 92 mm
    tab = tab_of([(0, 4, [(6, 5, "bass"), (1, 9, "melody")])], capo=7, scale=650.0)
    assert metrics.reach_rate(tab, spans=(80,)) == {80.0: 1.0}


def test_reach_rate_without_shapes_is_one(tab_of):
    assert metrics.reach_rate(tab_of(AS_TAB)) == {80.0: 1.0, 100.0: 1.0, 120.0: 1.0}


# --- 4. stretch and fast moves ----------------------------------------------------------------


def test_max_stretch(tab_of):
    r = metrics.stretch_and_moves(tab_of(REACH, scale=650.0))
    assert r["max_span_mm"] == pytest.approx(126.57, abs=0.01)


def test_big_jump_in_a_quarter_second_is_a_fast_move(tab_of):
    tab = tab_of([(0, 1, [(1, 1, "melody")]), (1, 1, [(1, 11, "melody")])])
    r = metrics.stretch_and_moves(tab)
    assert (r["moves"], r["fast_moves"]) == (1, 1)


def test_big_jump_with_two_seconds_is_slow(tab_of):
    tab = tab_of([(0, 1, [(1, 1, "melody")]), (8, 1, [(1, 11, "melody")])])
    r = metrics.stretch_and_moves(tab)
    assert (r["moves"], r["fast_moves"]) == (1, 0)


def test_notes_inside_the_four_fret_frame_are_no_move(tab_of):
    tab = tab_of(
        [(0, 1, [(1, 1, "melody")]), (1, 1, [(1, 4, "melody")]), (2, 1, [(1, 0, "melody")])]
    )
    assert metrics.stretch_and_moves(tab) == {"max_span_mm": 0.0, "moves": 0, "fast_moves": 0}


def test_open_string_gives_the_hand_time(tab_of):
    # fretted at slot 0, open string in between, next fretted note 2 s later: slow
    tab = tab_of(
        [(0, 1, [(1, 1, "melody")]), (1, 7, [(1, 0, "melody")]), (8, 1, [(1, 11, "melody")])]
    )
    assert metrics.stretch_and_moves(tab)["fast_moves"] == 0


# --- 5. monotonicity --------------------------------------------------------------------------


def _summary_score(tab):
    return tab.summary.difficulty


def test_monotonicity_all_rising(tab_of):
    tabs = {lv: tab_of(AS_TAB, level=lv, difficulty=d) for lv, d in [(1, 0.1), (3, 0.2), (5, 0.3)]}
    assert metrics.monotonicity(tabs, score=_summary_score) == 1.0


def test_monotonicity_one_drop_in_two_pairs(tab_of):
    tabs = {lv: tab_of(AS_TAB, level=lv, difficulty=d) for lv, d in [(1, 0.1), (2, 0.3), (3, 0.2)]}
    assert metrics.monotonicity(tabs, score=_summary_score) == 0.5


def test_monotonicity_tie_is_not_a_rise(tab_of):
    tabs = {lv: tab_of(AS_TAB, level=lv, difficulty=0.2) for lv in (1, 3)}
    assert metrics.monotonicity(tabs, score=_summary_score) == 0.0


def test_monotonicity_needs_two_levels(tab_of):
    assert math.isnan(metrics.monotonicity({1: tab_of(AS_TAB)}, score=_summary_score))


def test_difficulty_from_notes_ignores_wrong_shape_fields(tab_of):
    from tartal.eval.difficulty import difficulty

    stretch = [(0, 4, [(6, 1, "bass"), (1, 5, "melody")])]
    tab = tab_of(stretch, span=100.0)  # shape fields say span 0, 0 fingers
    recomputed = metrics.difficulty_from_notes(tab)
    assert recomputed > difficulty(tab)
    fixed = metrics.with_recomputed_shapes(tab)
    ev = fixed.bars[0].events[0]
    assert (ev.shape.fingers, ev.shape.position_fret) == (2, 1)
    assert ev.shape.span_mm == pytest.approx(fret_pos_mm(5, 648) - fret_pos_mm(1, 648), abs=0.01)
    assert recomputed == pytest.approx(difficulty(fixed), abs=1e-4)


def test_monotonicity_default_score_recomputes(tab_of):
    easy = tab_of([(0, 4, [(1, 1, "melody")])], level=1)
    hard = tab_of([(0, 4, [(6, 1, "bass"), (4, 3, "harmony"), (1, 5, "melody")])], level=3)
    assert metrics.monotonicity({1: easy, 3: hard}) == 1.0
    assert metrics.monotonicity({1: hard, 3: easy}) == 0.0


# --- 6. Indian checks -------------------------------------------------------------------------

GLIDE = {"type": "slide", "to_midi": 64, "dur_slots": 2}


def test_sa_error_in_cents_octave_tolerant(tab_of, ls_of):
    ls = ls_of(MELODY, tonic_hz=220.0 * 2 ** (100 / 1200))
    assert metrics.indian_checks(tab_of(AS_TAB), ls, 220.0)["sa_err_cents"] == pytest.approx(100.0)
    assert metrics.indian_checks(tab_of(AS_TAB), ls, 440.0)["sa_err_cents"] == pytest.approx(100.0)
    low = ls_of(MELODY, tonic_hz=220.0 * 2 ** (-30 / 1200))
    assert metrics.indian_checks(tab_of(AS_TAB), low, 110.0)["sa_err_cents"] == pytest.approx(30.0)


def test_sa_error_nan_without_annotation_or_estimate(tab_of, ls_of):
    assert math.isnan(
        metrics.indian_checks(tab_of(AS_TAB), ls_of(MELODY, tonic_hz=220.0))["sa_err_cents"]
    )
    assert math.isnan(metrics.indian_checks(tab_of(AS_TAB), ls_of(MELODY), 220.0)["sa_err_cents"])


def test_glide_on_one_string_is_a_slide(tab_of, ls_of):
    ls = ls_of([(0, 4, 62, GLIDE), (4, 4, 64)])
    one_string = tab_of([(0, 4, [(2, 3, "melody", "slide_to")]), (4, 4, [(2, 5, "melody")])])
    two_strings = tab_of([(0, 4, [(2, 3, "melody")]), (4, 4, [(1, 0, "melody")])])
    assert metrics.indian_checks(one_string, ls) == {
        "sa_err_cents": pytest.approx(math.nan, nan_ok=True),
        "glides": 1,
        "glide_slide_rate": 1.0,
    }
    assert metrics.indian_checks(two_strings, ls)["glide_slide_rate"] == 0.0


def test_no_glides_rate_is_nan(tab_of, ls_of):
    r = metrics.indian_checks(tab_of(AS_TAB), ls_of(MELODY))
    assert r["glides"] == 0 and math.isnan(r["glide_slide_rate"])
