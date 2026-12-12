from __future__ import annotations

import numpy as np

from tartal.listen.bass import bass_line, top_line


def ev(*rows):
    return np.array(rows, dtype=float).reshape(-1, 4)


def test_bass_line_keeps_lowest_in_range_per_slot():
    beats = np.arange(0.0, 4.0, 0.5)
    events = ev([0.0, 0.4, 40, 0.8], [0.01, 0.4, 52, 0.9], [0.5, 0.9, 60, 0.9], [0.5, 0.9, 45, 0.5])
    out = bass_line(events, beats)
    assert [(b.slot, b.midi) for b in out] == [(0, 40), (4, 45)]
    assert out[0].conf == 0.8


def test_bass_line_drops_out_of_range_notes():
    assert bass_line(ev([0.0, 0.4, 20, 0.8], [0.0, 0.4, 70, 0.8]), np.arange(0, 2, 0.5)) == []


def test_top_line_highest_per_onset_and_monophonic():
    events = ev([0.0, 0.6, 72, 0.8], [0.01, 0.6, 60, 0.8], [0.5, 1.0, 74, 0.8])
    out = top_line(events, 0.0, 10.0)
    assert [n.midi for n in out] == [72, 74]
    assert out[0].offset == 0.5  # clipped at the next melody onset


def test_top_line_skips_accompaniment_under_a_held_note():
    # melody E5 held 0-1 s; left hand starts A2 at 0.3 s and E3 at 0.6 s
    events = ev([0.0, 1.0, 76, 0.8], [0.3, 0.8, 45, 0.7], [0.6, 0.9, 52, 0.7], [1.0, 1.4, 74, 0.8])
    assert [n.midi for n in top_line(events, 0.0, 10.0)] == [76, 74]


def test_top_line_accepts_a_lower_note_after_the_melody_ends():
    events = ev([0.0, 0.4, 76, 0.8], [0.5, 0.9, 64, 0.7])
    assert [n.midi for n in top_line(events, 0.0, 10.0)] == [76, 64]


def test_top_line_drops_isolated_leaps():
    events = ev([0.0, 0.5, 74, 0.8], [0.5, 0.6, 93, 0.3], [0.6, 1.0, 76, 0.8], [1.0, 1.5, 78, 0.8])
    assert [n.midi for n in top_line(events, 0.0, 10.0)] == [74, 76, 78]


def test_top_line_window():
    events = ev([0.0, 0.4, 70, 0.8], [1.0, 1.4, 71, 0.8], [2.0, 2.4, 72, 0.8])
    assert [n.midi for n in top_line(events, 0.5, 1.5)] == [71]


def test_top_line_keeps_legato_steps_down():
    # each note rings into the next (Basic Pitch offsets overlap); steps of 1-2 semitones
    events = ev([0.0, 0.7, 78, 0.8], [0.6, 1.3, 76, 0.8], [1.2, 1.9, 73, 0.8])
    assert [n.midi for n in top_line(events, 0.0, 10.0)] == [78, 76, 73]
