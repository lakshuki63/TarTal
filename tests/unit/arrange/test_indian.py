"""Arranger in Indian mode: Sa-capo, drone, raga filter, one-string slides, techniques."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from tartal.arrange.arranger import arrange, arrange_with_capo
from tartal.arrange.capo import sa_capo, search_capo
from tartal.arrange.events import build_events, drone_pcs
from tartal.eval.timing import timing_report
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.indian import config as icfg_mod
from tartal.render.alphatex import render_alphatex
from tartal.schema import ArrangeOptions, DroneRegion, HandProfile, Key, LeadSheet, Tonic

_spec = importlib.util.spec_from_file_location(
    "_arrange_helpers", Path(__file__).with_name("conftest.py")
)
assert _spec is not None and _spec.loader is not None
_helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_helpers)
build_ls = _helpers.build_ls

PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0, level=1)
SA_D = Tonic(pc=2, hz=146.83, confidence=0.8, method="test")
BHAIRAV_D = [2, 3, 6, 7, 9, 10, 1]  # D Bhairav: komal Re (D#), komal Dha (A#)


def indian(ls: LeadSheet, *, drone: bool = False, allowed: list[int] | None = None) -> LeadSheet:
    ls = ls.model_copy(deep=True)
    ls.tonic = SA_D
    ls.key = Key(mode="raga", allowed_pcs=allowed or [2, 4, 6, 7, 9, 11, 1], confidence=0.8)
    if drone:
        ls.drone = [DroneRegion(start_slot=0, end_slot=ls.grid.n_slots, reason="no_chord")]
    return ls


def ornate(ls: LeadSheet, orns: dict[int, dict[str, Any]]) -> LeadSheet:
    """Set melody ornaments by note slot."""
    data = ls.model_dump()
    for n in data["melody"]["notes"]:
        if n["slot"] in orns:
            n["ornament"] = orns[n["slot"]]
    return LeadSheet.model_validate(data)


def melody_notes(tab):
    return [(e.slot, n) for b in tab.bars for e in b.events for n in e.notes if n.role == "melody"]


# --- Sa-aligned capo ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sa_pc", "capo"), [(6, 2), (2, 0), (9, 0), (4, 0), (11, 2), (0, 3), (1, 4)]
)
def test_sa_capo(sa_pc, capo):
    assert sa_capo(sa_pc) == capo


def test_sa_capo_respects_the_capos_tried():
    assert sa_capo(6, capos=(0, 1)) is None
    assert sa_capo(6, capos=(4, 5)) == 4  # D + 4


def tune() -> LeadSheet:
    # D-centred tune (Sa = D): D E F# A A F# E D
    mel = [
        (0, 4, 62),
        (4, 4, 64),
        (8, 4, 66),
        (12, 4, 69),
        (16, 4, 69),
        (20, 4, 66),
        (24, 4, 64),
        (28, 4, 62),
    ]
    return build_ls(mel, (), (), n_bars=2)


def test_capo_search_prefers_sa_capo(monkeypatch):
    ls = indian(tune())
    ls.tonic = Tonic(pc=6, hz=185.0, confidence=0.8, method="test")  # Sa = F#
    cfg = icfg_mod.indian_config()
    strong = cfg.model_copy(update={"sa_capo": cfg.sa_capo.model_copy(update={"bonus": 0.95})})
    monkeypatch.setattr("tartal.arrange.capo.indian_config", lambda: strong)
    capo, tab, costs = search_capo(ls, PROFILE, 1)
    assert capo == 2
    assert tab.summary.capo_costs == costs  # the real totals, not the prior
    assert any("Sa (F#) on the open E string" in w for w in tab.warnings)
    off, _, _ = search_capo(ls, PROFILE, 1, ArrangeOptions(indian_mode="off"))
    assert off == min(costs, key=lambda c: (costs[c], c))


# --- drone --------------------------------------------------------------------------------------


def sparse_alap() -> LeadSheet:
    # melody with a whole silent bar (bar 1) and chords the drone must ignore
    mel = [(0, 8, 62), (8, 4, 64), (32, 4, 66), (36, 12, 62)]
    return build_ls(mel, [(0, 8, 40)], [(0, 16, "C:maj"), (16, 32, "G:maj")], n_bars=3)


def test_drone_events_play_sa_and_ignore_chords():
    ls = indian(sparse_alap(), drone=True)
    events = build_events(ls)
    assert drone_pcs(ls) == (2, 9)
    assert all(e.drone and e.chord_pcs == (2, 9) and e.root_pc == 2 for e in events)
    assert all(e.bass_midi is None for e in events)  # the detected bass is not the drone
    assert 16 in {e.slot for e in events if e.kind == "beat"}  # Sa in the silent bar


def test_drone_without_pa_uses_ma():
    ls = indian(sparse_alap(), drone=True, allowed=[2, 4, 7, 11])  # no Pa (A)
    assert drone_pcs(ls) == (2, 7)


@pytest.mark.parametrize("level", [1, 3, 5])
def test_drone_tab_plays_sa_on_the_downbeats(level):
    ls = indian(sparse_alap(), drone=True)
    tab = arrange_with_capo(ls, PROFILE, level, ArrangeOptions(), capo=0)
    drones = [(e.slot, n) for b in tab.bars for e in b.events for n in e.notes if n.role == "drone"]
    assert drones and all(n.midi % 12 in (2, 9) for _, n in drones)
    assert any(s == 0 and n.midi % 12 == 2 for s, n in drones)  # Sa on sam
    assert not any("voicing:" in e.shape.id for b in tab.bars for e in b.events)
    assert timing_report(tab, ls).rests_kept == 1.0
    if level == 1:
        assert all(n.fret == 0 for _, n in drones)  # open D string


def test_indian_mode_off_ignores_drone():
    ls = indian(sparse_alap(), drone=True)
    tab = arrange_with_capo(ls, PROFILE, 3, ArrangeOptions(indian_mode="off"), capo=0)
    roles = {n.role for b in tab.bars for e in b.events for n in e.notes}
    assert "drone" not in roles


# --- raga filter --------------------------------------------------------------------------------


@pytest.mark.parametrize("level", [3, 4, 5])
def test_raga_filter_keeps_accompaniment_in_the_raga(level):
    mel = [(0, 8, 62), (8, 8, 63), (16, 8, 66), (24, 8, 67)]
    ls = indian(
        build_ls(mel, [(0, 16, 38), (16, 16, 43)], [(0, 16, "G:maj"), (16, 16, "G:maj")], n_bars=2),
        allowed=BHAIRAV_D,
    )
    tab = arrange_with_capo(ls, PROFILE, level, ArrangeOptions(), capo=0)
    acc = [n for b in tab.bars for e in b.events for n in e.notes if n.role != "melody"]
    assert acc and all(n.midi % 12 in BHAIRAV_D for n in acc)
    # B (11) is a G-major chord tone but not in Bhairav: never offered
    plain = arrange_with_capo(ls, PROFILE, level, ArrangeOptions(indian_mode="off"), capo=0)
    assert [n.midi for _, n in melody_notes(tab)] == [n.midi for _, n in melody_notes(plain)]


# --- ornaments -> techniques --------------------------------------------------------------------


def glide_ls() -> LeadSheet:
    mel = [(0, 4, 62), (4, 4, 64), (8, 8, 69), (16, 8, 67), (24, 8, 66)]
    ls = indian(build_ls(mel, (), (), n_bars=2))
    return ornate(
        ls,
        {
            0: {"type": "slide", "to_midi": 64, "dur_slots": 1},
            8: {"type": "vibrato", "depth_cents": 60, "rate_hz": 6},
            16: {"type": "bend", "cents": 50},
            24: {"type": "grace", "from_midi": 67},
        },
    )


@pytest.mark.parametrize("level", [3, 4, 5])
@pytest.mark.parametrize("capo", [0, 2, 5])
def test_glides_are_on_one_string(level, capo):
    tab = arrange_with_capo(glide_ls(), PROFILE, level, ArrangeOptions(), capo=capo)
    mel = melody_notes(tab)
    a, b = mel[0][1], mel[1][1]
    assert a.technique == "slide_to"
    assert a.string == b.string and a.fret > 0 and b.fret > 0


def test_ornaments_per_level():
    techs = {}
    for level in (1, 2, 3, 4, 5):
        tab = arrange_with_capo(glide_ls(), PROFILE, level, ArrangeOptions(), capo=0)
        techs[level] = [n.technique for _, n in melody_notes(tab)]
    assert techs[1] == techs[2] == [None] * 5
    assert techs[3] == techs[4] == ["slide_to", None, None, None, None]
    assert techs[5][0] == "slide_to"
    assert techs[5][2] == "vibrato" and techs[5][3] == "bend:50"
    assert techs[5][4] is not None and techs[5][4].startswith("grace:")


def test_grace_fret_is_on_the_same_string():
    tab = arrange_with_capo(glide_ls(), PROFILE, 5, ArrangeOptions(), capo=0)
    n = melody_notes(tab)[4][1]
    g = int(n.technique.split(":")[1])
    assert g - n.fret == 1  # G is one semitone over F#


def test_slide_is_dropped_when_the_target_note_is_missing():
    mel = [(0, 4, 62), (8, 4, 64)]  # a rest between: no legato slide
    ls = ornate(
        indian(build_ls(mel, (), (), n_bars=1)),
        {0: {"type": "slide", "to_midi": 64, "dur_slots": 1}},
    )
    assert all(e.ornament is None for e in build_events(ls, ornaments="all"))


def test_no_chord_event_under_a_slide():
    mel = [(0, 8, 62), (8, 8, 64)]
    ls = indian(build_ls(mel, [(4, 4, 45)], [(0, 4, "C:maj"), (4, 12, "G:maj")], n_bars=1))
    ls = ornate(ls, {0: {"type": "slide", "to_midi": 64, "dur_slots": 1}})
    events = build_events(ls, ornaments="slides")
    assert [e.slot for e in events] == [0, 8]
    assert events[0].dur_slots == 8


@pytest.mark.parametrize("level", [1, 3, 5])
def test_indian_tabs_pass_hand_rules_and_are_deterministic(level):
    ls = indian(glide_ls(), drone=True)
    a = arrange(ls, PROFILE, level)
    b = arrange(ls, PROFILE, level)
    assert a.model_dump_json() == b.model_dump_json()
    cfg = level_config(level)
    for bar in a.bars:
        for e in bar.events:
            notes = tuple(sorted((n.string, n.fret) for n in e.notes))
            mel = next(((n.string, n.fret) for n in e.notes if n.role == "melody"), None)
            assert not check(notes, a.capo, PROFILE, cfg, melody=mel)


def test_alphatex_writes_the_techniques():
    tab = arrange_with_capo(glide_ls(), PROFILE, 5, ArrangeOptions(), capo=0)
    tex = render_alphatex(tab)
    assert "{sl}" in tex and "{v}" in tex and "{b (0 1)}" in tex and "{gr}" in tex


def test_sam_flags_follow_the_tala():
    ls = indian(build_ls([(s, 4, 62) for s in range(0, 64, 4)], (), (), n_bars=4))
    ls.meter.tala = "keherwa"  # 8 beats = 2 bars of 4
    sams = [e.slot for e in build_events(ls) if e.sam]
    assert sams == [0, 32]
    ls.meter.tala = None
    assert not any(e.sam for e in build_events(ls))


def test_glide_metric_counts_one_string_slides():
    from tartal.eval.indian import glide_slides, playable_glides

    ls = glide_ls()
    assert playable_glides(ls) == [0]
    r1 = glide_slides(arrange_with_capo(ls, PROFILE, 1, ArrangeOptions(), capo=0), ls)
    r3 = glide_slides(arrange_with_capo(ls, PROFILE, 3, ArrangeOptions(), capo=0), ls)
    assert (r1.glides, r1.slides, r1.rate) == (1, 0, 0.0)  # level 1 drops ornaments
    assert (r3.glides, r3.slides, r3.rate) == (1, 1, 1.0)
    plain = build_ls([(0, 4, 62)], (), (), n_bars=1)
    tab = arrange_with_capo(plain, PROFILE, 3, ArrangeOptions(), capo=0)
    assert glide_slides(tab, plain).rate is None
