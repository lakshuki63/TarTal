"""Stage 5: textures (config-driven), the min_note_s merge and texture events."""

from __future__ import annotations

import itertools
from collections import Counter

import pytest

from tartal.arrange.arranger import arrange
from tartal.arrange.candidates import candidates
from tartal.arrange.events import Event, build_events, merge_short_notes
from tartal.arrange.textures import FILL_STRINGS, TEXTURES, expand_events
from tartal.config import load_config
from tartal.hand.levels import level_config, load_levels, texture_spec
from tartal.schema import ArrangeOptions, HandProfile, TabIR

PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0)
TUNING = (64, 59, 55, 50, 45, 40)


def ev(melody=None, bass=None, chord=(), root=None, beat_pos=0, **kw) -> Event:
    return Event(
        slot=kw.pop("slot", 0),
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
        **kw,
    )


def events_of(tab: TabIR):
    return [e for b in tab.bars for e in b.events]


# --- config -------------------------------------------------------------------------------------


def test_textures_are_defined_in_config_and_match_the_schema() -> None:
    assert set(load_config("levels")["textures"]) == set(TEXTURES)
    levels = load_levels()
    assert [levels[k].texture for k in range(1, 6)] == [
        "melody_open_bass",
        "melody_bass_13",
        "arpeggio",
        "fingerstyle_alt_bass",
        "fingerstyle_full",
    ]
    assert texture_spec("melody_bass") == texture_spec("melody_bass_13")  # schema 1.0 alias
    with pytest.raises(ValueError):
        texture_spec("strumming")


def test_unknown_texture_in_levels_yaml_fails(tmp_path) -> None:
    raw = load_config("levels")
    raw["levels"][3]["texture"] = "strumming"
    import yaml

    (tmp_path / "levels.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown texture"):
        load_levels(tmp_path)


# --- min_note_s: keep the song's rhythm --------------------------------------------------------

GRID_120 = [k * 0.125 for k in range(64)]  # 120 bpm: one 16th = 0.125 s


def test_merge_short_notes_never_moves_onsets_or_fills_rests() -> None:
    notes = [(0, 1, 60), (1, 1, 62), (2, 2, 64), (5, 1, 65), (8, 4, 67)]
    # 0 -> 1 is 0.125 s < 0.2 s: merged (legato, same length: the first keeps its pitch);
    # slot 4 stays a rest and slot 5 keeps its own onset
    want = [(0, 2, 60), (2, 2, 64), (5, 1, 65), (8, 4, 67)]
    assert merge_short_notes(notes, GRID_120, 0.2) == want
    assert merge_short_notes(notes, GRID_120, 0.0) == notes
    assert merge_short_notes(notes, None, 0.2) == notes


def test_merge_short_notes_longer_note_keeps_its_pitch() -> None:
    assert merge_short_notes([(0, 1, 60), (1, 4, 62)], GRID_120, 0.2) == [(0, 5, 62)]


def test_merge_short_notes_with_a_rest_between_keeps_the_longer() -> None:
    grid = [k * 0.1 for k in range(16)]
    assert merge_short_notes([(0, 1, 60), (2, 3, 62)], grid, 0.25) == [(2, 3, 62)]
    assert merge_short_notes([(0, 3, 60), (4, 1, 62)], grid, 0.45) == [(0, 3, 60)]


def test_level_1_merges_fast_notes_and_keeps_slow_sixteenths(make_ls) -> None:
    ls = make_ls(melody=[(0, 1, 72), (1, 1, 74), (2, 1, 76), (3, 1, 77), (5, 3, 72)])  # 120 bpm
    evs = build_events(ls, level_config(1).min_note_s)
    assert [(e.slot, e.melody_midi) for e in evs] == [(0, 72), (2, 76), (5, 72)]
    assert evs[1].dur_slots == 2  # 76 + 77 legato; slot 4 stays a rest before 72
    assert len(build_events(ls, level_config(3).min_note_s)) == 5
    slow = make_ls(melody=[(0, 1, 72), (1, 1, 74), (2, 2, 76)], bpm=60)  # 16th = 0.25 s
    assert len(build_events(slow, level_config(1).min_note_s)) == 3


# --- level 1: open bass only if it is a chord tone ------------------------------------------------


def test_open_bass_only_when_a_chord_tone() -> None:
    cfg = level_config(1)
    a_min = candidates(ev(melody=69, chord=(9, 0, 4), root=9), PROFILE, cfg, 0, "melody_open_bass")
    assert {c.bass for c in a_min if c.bass} == {(5, 0)}  # open A
    c_maj = candidates(ev(melody=67, chord=(0, 4, 7), root=0), PROFILE, cfg, 0, "melody_open_bass")
    assert not any(c.bass for c in c_maj)  # no open C string
    # detected bass F (not a chord tone of A minor): no open bass at all
    odd = candidates(
        ev(melody=69, bass=41, chord=(9, 0, 4), root=9), PROFILE, cfg, 0, "melody_open_bass"
    )
    assert not any(c.bass for c in odd)


def test_level_1_melody_only_on_strings_1_to_3() -> None:
    cfg = level_config(1)
    for m in range(55, 70):
        for c in candidates(ev(melody=m), PROFILE, cfg, 0, "melody_open_bass"):
            assert c.melody is None or c.melody[0] in (1, 2, 3)


# --- alternating bass, fills, voicings ----------------------------------------------------------


def test_alternating_bass_adds_beat_events_with_root_and_fifth(song) -> None:
    cfg = level_config(4)
    spec = texture_spec("fingerstyle_alt_bass")
    evs = expand_events(build_events(song), song, spec, cfg)
    beats = {e.slot: e for e in evs if e.slot % 4 == 0}
    assert set(beats) == set(range(0, 64, 4))  # every beat of the 4 bars has an event
    assert any(e.kind == "beat" for e in evs)
    c_bar = [beats[s] for s in (0, 4, 8, 12)]  # C major bar
    assert [e.bass_target_pc for e in c_bar] == [0, 7, 0, 7]
    slots = [e.slot for e in evs]
    assert slots == sorted(slots) and len(set(slots)) == len(slots)
    for a, b in itertools.pairwise(evs):
        assert a.slot + a.dur_slots <= b.slot


def test_alternating_bass_in_the_tab(song) -> None:
    # the tune in first position, so the hand can reach a bass note on most beats
    low = song.model_copy(deep=True)
    for n in low.melody.notes:
        n.midi -= 12
    tab = arrange(low, PROFILE, 4, ArrangeOptions(capo=0))
    bass_slots = {e.slot for e in events_of(tab) for n in e.notes if n.role == "bass"}
    assert len(bass_slots & set(range(0, 64, 4))) >= 12  # most beats carry a bass note


def test_arpeggio_fills_sit_under_the_held_melody(song) -> None:
    tab = arrange(song, PROFILE, 3, ArrangeOptions(capo=0))
    evs = events_of(tab)
    fills = [e for e in evs if e.notes and all(n.role == "harmony" for n in e.notes)]
    assert fills, "level 3 should add fill events"
    mel_slots = sorted((e.slot, n.midi) for e in evs for n in e.notes if n.role == "melody")
    for f in fills:
        held = [m for s, m in mel_slots if s < f.slot][-1]
        assert all(n.midi < held and n.string in FILL_STRINGS for n in f.notes)
        assert 1 <= len(f.notes) <= 2
        assert f.slot % 2 == 0  # free 8ths only


def test_fingerstyle_uses_shape_voicings(song) -> None:
    tab = arrange(song, PROFILE, 4, ArrangeOptions(capo=0))
    ids = Counter(e.shape.id for e in events_of(tab))
    assert any("voicing:" in i for i in ids)
    roles = Counter(n.role for e in events_of(tab) for n in e.notes)
    assert roles["harmony"] > 0 and roles["bass"] > 0


@pytest.mark.parametrize("texture", TEXTURES)
def test_every_texture_gives_a_valid_rule_checked_tab(song, texture) -> None:
    from tartal.hand.rules import check

    for level in (1, 3, 5):
        tab = arrange(song, PROFILE, level, ArrangeOptions(capo=0, texture=texture))
        TabIR.model_validate_json(tab.model_dump_json())
        cfg = level_config(level)
        for e in events_of(tab):
            notes = tuple((n.string, n.fret) for n in e.notes)
            mel = next(((n.string, n.fret) for n in e.notes if n.role == "melody"), None)
            assert check(notes, 0, PROFILE, cfg, melody=mel) == []
            if texture == "melody":
                assert all(n.role == "melody" for n in e.notes)


def test_melody_texture_has_no_texture_events(song) -> None:
    evs = expand_events(build_events(song), song, texture_spec("melody"), level_config(5))
    assert all(e.kind == "main" for e in evs)
