from __future__ import annotations

import numpy as np
import pytest

from tartal.arrange.arranger import arrange, choose_melody_octave, frame_move
from tartal.hand.costs import c_move
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.schema import ArrangeOptions, HandProfile, TabIR

PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0)


def _all_events(tab: TabIR):
    return [e for b in tab.bars for e in b.events]


@pytest.mark.parametrize("level", [1, 3, 5])
@pytest.mark.parametrize("capo", [0, 3])
def test_output_valid_rules_and_melody_on_top(song, golden_ls, level, capo) -> None:
    cfg = level_config(level)
    for ls in (song, golden_ls):
        tab = arrange(ls, PROFILE, level, ArrangeOptions(capo=capo))
        TabIR.model_validate_json(tab.model_dump_json())  # round-trips through the contract
        evs = _all_events(tab)
        assert evs
        for e in evs:
            notes = tuple((n.string, n.fret) for n in e.notes)
            mel = [(n.string, n.fret) for n in e.notes if n.role == "melody"]
            assert check(notes, capo, PROFILE, cfg, melody=mel[0] if mel else None) == []
            if mel:
                top = max(n.midi for n in e.notes)
                assert next(n.midi for n in e.notes if n.role == "melody") == top
            assert e.shape.barre is None or e.shape.barre >= 0
        slots = [e.slot for e in evs]
        assert slots == sorted(slots)


def test_melody_pitches_kept_when_playable(song) -> None:
    # highest note F5 (77) needs fret 13 on string 1 -> level 5 (max_fret 15)
    tab = arrange(song, PROFILE, 5, ArrangeOptions(capo=0))
    mel = [n.midi for e in _all_events(tab) for n in e.notes if n.role == "melody"]
    assert mel == [n.midi for n in song.melody.notes]
    assert tab.summary.melody_coverage == 1.0
    assert tab.summary.chord_coverage > 0
    assert tab.warnings == []


def test_out_of_range_melody_moves_an_octave_with_a_warning(song) -> None:
    tab = arrange(song, PROFILE, 3, ArrangeOptions(capo=0))
    mel = [n.midi for e in _all_events(tab) for n in e.notes if n.role == "melody"]
    want = [n.midi for n in song.melody.notes]
    assert all(m - w in (0, -12, 12, -24) for m, w in zip(mel, want, strict=True))
    assert any("octave" in w for w in tab.warnings)


def test_bass_appears_on_downbeats_at_level_3(song) -> None:
    tab = arrange(song, PROFILE, 3, ArrangeOptions(capo=0, texture="melody_bass"))
    down = [e for e in _all_events(tab) if e.slot % 16 == 0]
    assert any(any(n.role == "bass" for n in e.notes) for e in down)


def test_melody_texture_has_no_bass(song) -> None:
    tab = arrange(song, PROFILE, 5, ArrangeOptions(capo=0, texture="melody"))
    assert all(n.role == "melody" for e in _all_events(tab) for n in e.notes)


def test_deterministic_json(golden_ls, song) -> None:
    for ls in (golden_ls, song):
        a = arrange(ls, PROFILE, 3, ArrangeOptions(capo=0)).model_dump_json()
        b = arrange(ls, PROFILE, 3, ArrangeOptions(capo=0)).model_dump_json()
        assert a == b


def test_capo_auto_runs_the_capo_search(song) -> None:
    tab = arrange(song, PROFILE, 1)
    assert 0 <= tab.capo <= 7 and tab.summary.capo_auto
    assert tab.summary.capo_costs is not None and len(tab.summary.capo_costs) == 8


def test_bars_cover_the_song(song) -> None:
    tab = arrange(song, PROFILE, 1, ArrangeOptions(capo=0))
    assert [b.index for b in tab.bars] == [0, 1, 2, 3]
    assert [b.section for b in tab.bars] == ["P1", "P2", "P3", "P4"]
    assert tab.time_sig == (4, 4) and tab.leadsheet_sha == "synthetic"


def test_sections_option_keeps_only_those(song) -> None:
    tab = arrange(song, PROFILE, 3, ArrangeOptions(capo=0, sections=["P2"]))
    assert {e.slot // 16 for e in _all_events(tab)} == {1}


def test_level1_stays_in_first_position(song) -> None:
    tab = arrange(song, PROFILE, 1, ArrangeOptions(capo=0))
    assert all(n.fret <= 5 for e in _all_events(tab) for n in e.notes)
    assert all(e.shape.barre is None for e in _all_events(tab))


def test_frame_move_down_matches_c_move() -> None:
    """Moving down out of the frame: new base = the note's fret, cost = hand.costs.c_move."""
    rng = np.random.default_rng(0)
    for _ in range(200):
        cur = int(rng.integers(1, 12))
        prev = cur + int(rng.integers(1, 8))
        dt = float(rng.uniform(0.05, 1.0))
        cost, nb = frame_move([prev], [0.0], [cur], [cur], dt, PROFILE)
        assert nb[0, 0] == cur
        assert cost[0, 0] == pytest.approx(c_move(prev, [(2, cur)], dt, 0, PROFILE))


def test_frame_move_inside_frame_is_free() -> None:
    cost, nb = frame_move([5, 5, 5], [0.0] * 3, [5, 6, 8], [5, 8, 8], 0.1, PROFILE)
    assert np.all(cost == 0) and np.all(nb == 5)


def test_frame_move_up_shifts_the_least() -> None:
    # frame 5-8, note at 10 -> base 7 (frame 7-10); chord 9..10 -> base 7; stretch 9..13 -> base 9
    cost, nb = frame_move([5], [0.0], [10, 9, 9], [10, 10, 13], 0.5, PROFILE)
    assert nb.tolist() == [[7, 7, 9]]
    assert np.all(cost > 0)


def test_frame_move_open_and_first_events() -> None:
    cost, nb = frame_move([-1, 4], [0.0, 0.0], [-1, 7], [-1, 7], 0.5, PROFILE)
    assert nb.tolist() == [[-1, 7], [4, 4]]
    assert cost[0].tolist() == [0.0, 0.0] and cost[1, 0] == 0.0 and cost[1, 1] == 0.0
    cost, nb = frame_move([4], [0.0], [9], [9], 0.5, PROFILE)
    assert nb[0, 0] == 6 and cost[0, 0] > 0


def test_choose_melody_octave(make_ls) -> None:
    from tartal.arrange.events import build_events

    tuning = PROFILE.tuning
    high = build_events(make_ls(melody=[(0, 4, 72), (4, 4, 76), (8, 4, 79)]))
    assert choose_melody_octave(high, tuning, 0, 5) == -12  # level 1: up to A4 (69)
    assert choose_melody_octave(high, tuning, 0, 15) == 0
    low = build_events(make_ls(melody=[(0, 4, 30), (4, 4, 35)]))
    assert choose_melody_octave(low, tuning, 0, 5) == 12
    assert choose_melody_octave([], tuning, 0, 5) == 0


def test_whole_melody_moves_one_octave_at_level_1(song) -> None:
    tab = arrange(song, PROFILE, 1, ArrangeOptions(capo=0))
    mel = [n.midi for e in _all_events(tab) for n in e.notes if n.role == "melody"]
    want = [n.midi for n in song.melody.notes]
    assert mel == [m - 12 for m in want]
    assert any("octave lower" in w for w in tab.warnings)


def test_empty_leadsheet_gives_empty_tab(make_ls) -> None:
    tab = arrange(make_ls(), PROFILE, 1)
    assert _all_events(tab) == [] and tab.summary.total_cost == 0.0
