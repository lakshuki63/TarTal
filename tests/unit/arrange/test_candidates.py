from __future__ import annotations

import pytest

from tartal.arrange.candidates import K_MAX, candidates, melody_positions
from tartal.arrange.events import Event
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.schema import HandProfile

TUNING = (64, 59, 55, 50, 45, 40)
PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0)


def ev(melody=None, bass=None, chord=(), root=None, beat_pos=0, slot=0) -> Event:
    return Event(
        slot=slot,
        dur_slots=4,
        t_s=0.0,
        dt_s=0.5,
        melody_midi=melody,
        bass_midi=bass,
        chord_pcs=tuple(chord),
        root_pc=root,
        bass_pc=root,
        chord_conf=0.8,
        section="P1",
        beat_pos=beat_pos,
        bar=0,
    )


def pitch(n, capo=0):
    return TUNING[n[0] - 1] + capo + n[1]


def test_melody_positions() -> None:
    assert melody_positions(64, TUNING, 0, 5) == [(1, 0), (2, 5)]
    assert melody_positions(64, TUNING, 0, 9) == [(1, 0), (2, 5), (3, 9)]
    assert melody_positions(64, TUNING, 2, 5) == [(2, 3)]


@pytest.mark.parametrize("level", [1, 3, 5])
@pytest.mark.parametrize("texture", ["melody", "melody_open_bass", "melody_bass"])
def test_every_candidate_passes_rules_and_melody_on_top(level, texture) -> None:
    cfg = level_config(level)
    for capo in (0, 2):
        for midi in range(52, 80):
            e = ev(melody=midi, bass=36 + midi % 12, chord=(0, 4, 7), root=0)
            cs = candidates(e, PROFILE, cfg, capo, texture)
            assert 1 <= len(cs) <= K_MAX
            for c in cs:
                if c.is_rest:
                    continue
                assert check(c.notes, capo, PROFILE, cfg, melody=c.melody) == []
                assert c.melody is not None
                assert pitch(c.melody, capo) == midi + c.octave_shift
                assert all(pitch(n, capo) <= pitch(c.melody, capo) for n in c.notes)


def test_sorted_by_local_cost() -> None:
    cs = candidates(
        ev(melody=64, bass=48, chord=(0, 4, 7), root=0), PROFILE, level_config(3), 0, "melody_bass"
    )
    assert [c.local for c in cs] == sorted(c.local for c in cs)


def test_octave_fallback_costs_melody_octave() -> None:
    cfg = level_config(1)  # max_fret 5 -> highest note E4+5 = A4 (69)
    cs = candidates(ev(melody=81), PROFILE, cfg, 0, "melody")
    assert cs and all(c.octave_shift == -12 for c in cs)
    assert cs[0].c_music >= cfg.w.melody_octave
    # level 1 melody strings 1-3: under G3 (55) -> up an octave
    low = candidates(ev(melody=45), PROFILE, cfg, 0, "melody")
    assert low and all(c.octave_shift == 12 for c in low)


def test_bass_only_on_allowed_beats() -> None:
    cfg1 = level_config(1)  # bass_beats [0]
    on = candidates(
        ev(melody=72, bass=48, chord=(0, 4, 7), root=0, beat_pos=0), PROFILE, cfg1, 0, "melody_bass"
    )
    off = candidates(
        ev(melody=72, bass=48, chord=(0, 4, 7), root=0, beat_pos=1), PROFILE, cfg1, 0, "melody_bass"
    )
    between = candidates(
        ev(melody=72, bass=48, chord=(0, 4, 7), root=0, beat_pos=None),
        PROFILE,
        level_config(5),
        0,
        "melody_bass",
    )
    assert any(c.bass for c in on)
    assert not any(c.bass for c in off)
    assert not any(c.bass for c in between)


def test_open_bass_texture_uses_open_strings_only() -> None:
    cs = candidates(
        ev(melody=72, bass=45, chord=(9, 0, 4), root=9),
        PROFILE,
        level_config(1),
        0,
        "melody_open_bass",
    )
    basses = [c.bass for c in cs if c.bass]
    assert basses and all(b[1] == 0 for b in basses)


def test_melody_texture_never_adds_bass() -> None:
    cs = candidates(
        ev(melody=72, bass=48, chord=(0, 4, 7), root=0), PROFILE, level_config(5), 0, "melody"
    )
    assert not any(c.bass for c in cs)


def test_missing_downbeat_bass_costs_a_little() -> None:
    cfg = level_config(3)
    cs = candidates(ev(melody=72, bass=48, chord=(0, 4, 7), root=0), PROFILE, cfg, 0, "melody_bass")
    with_bass = min(c.c_music for c in cs if c.bass)
    without = min(c.c_music for c in cs if not c.bass)
    assert without > with_bass


def test_unplayable_event_gets_one_rest_candidate() -> None:
    tiny = HandProfile(max_span_mm=1.0)
    cfg = level_config(1)
    # 30 is below the guitar even an octave up (42 needs fret 2 on low E: playable) -> use 20
    cs = candidates(ev(melody=20), tiny, cfg, 0, "melody")
    assert len(cs) == 1 and cs[0].is_rest
    assert cs[0].c_music == pytest.approx(cfg.w.melody)


def test_bass_only_event_may_rest() -> None:
    cs = candidates(
        ev(bass=45, chord=(9, 0, 4), root=9), PROFILE, level_config(3), 0, "melody_bass"
    )
    assert any(c.is_rest for c in cs) and any(c.bass for c in cs)


def test_bass_only_on_low_strings() -> None:
    for cfg in (level_config(3), level_config(5)):
        cs = candidates(
            ev(melody=79, bass=55, chord=(7, 11, 2), root=7), PROFILE, cfg, 0, "melody_bass"
        )
        basses = [c.bass for c in cs if c.bass]
        assert basses and all(b[0] >= 4 for b in basses)
