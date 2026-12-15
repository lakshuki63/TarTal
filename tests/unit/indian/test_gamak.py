"""Gamak segmentation on synthetic f0 curves (stage 6 done-when)."""

from __future__ import annotations

import numpy as np
import pytest

from tartal.indian.config import indian_config
from tartal.indian.gamak import oscillation, segment_f0
from tartal.listen.notes import quantise_notes

HOP = 0.01
C4, D4, E4 = 6000.0, 6200.0, 6400.0


def track(*parts: tuple[str, float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Parts: ("steady", cents, _, ms) | ("glide", from, to, ms) | ("vib", centre, depth, ms)
    | ("rest", 0, 0, ms). Vibrato at 6 Hz."""
    cents: list[float] = []
    for kind, a, b, ms in parts:
        n = round(ms / 1000 / HOP)
        if kind == "steady":
            cents += [a] * n
        elif kind == "glide":
            cents += list(np.linspace(a, b, n, endpoint=False))
        elif kind == "vib":
            x = np.arange(n) * HOP
            cents += list(a + b * np.sin(2 * np.pi * 6.0 * x))
        else:
            cents += [np.nan] * n
    c = np.array(cents)
    t = np.arange(len(c)) * HOP
    conf = np.where(np.isfinite(c), 0.9, 0.0)
    return t, c, conf


def test_steady_note_is_one_note():
    notes = segment_f0(*track(("steady", D4, 0, 500)))
    assert len(notes) == 1
    assert notes[0].midi == 62 and notes[0].ornament is None
    assert notes[0].offset - notes[0].onset == pytest.approx(0.5, abs=0.02)


def test_small_wobble_stays_steady():
    t, c, conf = track(("steady", D4, 0, 500))
    c = c + 8 * np.sin(2 * np.pi * 5 * t)  # 8 cents: not a gamak
    notes = segment_f0(t, c, conf)
    assert [n.midi for n in notes] == [62] and notes[0].ornament is None


def test_glide_c_to_d_in_200ms_is_a_slide():
    notes = segment_f0(
        *track(("steady", C4, 0, 300), ("glide", C4, D4, 200), ("steady", D4, 0, 300))
    )
    assert [n.midi for n in notes] == [60, 62]
    orn = notes[0].ornament
    assert orn is not None and orn["type"] == "slide" and orn["to_midi"] == 62
    t0, t1 = orn["glide"]
    assert t1 - t0 == pytest.approx(0.2, abs=0.06)
    assert notes[0].offset == pytest.approx(notes[1].onset)  # legato into the target


def test_step_change_is_not_a_slide():
    notes = segment_f0(*track(("steady", C4, 0, 300), ("steady", D4, 0, 300)))
    assert [n.midi for n in notes] == [60, 62]
    assert all(n.ornament is None for n in notes)


def test_too_slow_glide_is_not_a_slide():
    notes = segment_f0(
        *track(("steady", C4, 0, 300), ("glide", C4, D4, 900), ("steady", D4, 0, 300))
    )
    assert all(n.ornament is None or n.ornament["type"] != "slide" for n in notes)


def test_6hz_60_cent_wobble_is_vibrato():
    notes = segment_f0(*track(("vib", D4, 60, 1000)))
    assert len(notes) == 1
    orn = notes[0].ornament
    assert notes[0].midi == 62 and orn is not None and orn["type"] == "vibrato"
    assert orn["rate_hz"] == pytest.approx(6.0, abs=1.0)
    assert 30 <= orn["depth_cents"] <= 80


def test_steady_then_vibrato_is_one_note():
    notes = segment_f0(*track(("steady", D4, 0, 300), ("vib", D4, 60, 700)))
    assert len(notes) == 1 and notes[0].ornament["type"] == "vibrato"


def test_off_semitone_oscillation_is_a_bend():
    notes = segment_f0(*track(("vib", D4 + 50, 60, 1000)))  # centre between D and D#
    assert len(notes) == 1
    assert notes[0].midi == 62 and notes[0].ornament["type"] == "bend"
    assert notes[0].ornament["cents"] == pytest.approx(50, abs=10)


def test_short_approach_note_is_grace():
    notes = segment_f0(*track(("steady", E4, 0, 40), ("steady", D4, 0, 400)))
    assert [n.midi for n in notes] == [62]
    assert notes[0].ornament == {"type": "grace", "from_midi": 64}


def test_grace_between_two_notes():
    notes = segment_f0(
        *track(("steady", C4, 0, 300), ("steady", E4, 0, 40), ("steady", D4, 0, 300))
    )
    assert [n.midi for n in notes] == [60, 62]
    assert notes[1].ornament == {"type": "grace", "from_midi": 64}


def test_sa_grid_rounding():
    # a singer 45 cents sharp: D4 + 45 would round to D#4 on A440, but is D on the Sa grid
    notes = segment_f0(*track(("steady", D4 + 45, 0, 400)), sa_offset=40.0)
    assert notes[0].midi == 62


def test_rests_split_notes():
    notes = segment_f0(*track(("steady", C4, 0, 300), ("rest", 0, 0, 200), ("steady", C4, 0, 300)))
    assert len(notes) == 2


def test_oscillation_rejects_noise():
    cfg = indian_config().gamak
    rng = np.random.default_rng(0)
    assert oscillation(rng.normal(0, 5, 100), HOP, cfg) is None


def test_quantised_slide_gets_dur_slots():
    notes = segment_f0(
        *track(("steady", C4, 0, 300), ("glide", C4, D4, 200), ("steady", D4, 0, 300))
    )
    beats = np.arange(0, 3.0, 0.5)  # 120 bpm: a slot = 125 ms
    q = quantise_notes(notes, beats, 4)
    assert q[0].ornament is not None and q[0].ornament.type == "slide"
    assert q[0].ornament.to_midi == 62 and q[0].ornament.dur_slots >= 1


def test_fast_two_note_run_stays_notes_not_vibrato():
    # murki: C D C D C D, 80 ms each, between two held notes (S01-like); no note on C#
    run = []
    for k in range(6):
        run.append(("steady", C4 if k % 2 == 0 else D4, 0, 80))
    notes = segment_f0(*track(("steady", E4, 0, 300), *run, ("steady", E4, 0, 300)))
    assert 61 not in [n.midi for n in notes]
    assert {60, 62} <= {n.midi for n in notes}
    assert not any(n.ornament and n.ornament["type"] in ("vibrato", "bend") for n in notes)
