"""Difficulty score on hand-built tiny tabs (answers worked out by hand)."""

from __future__ import annotations

import pytest

from tartal.eval.difficulty import DifficultyWeights, components, difficulty, load_weights
from tartal.schema import Bar, EventCost, HandProfile, Shape, TabEvent, TabIR, TabNote, TabSummary

TUNING = [64, 59, 55, 50, 45, 40]


def tab_of(events_per_bar, fast_moves=0, span=100.0, capo=0) -> TabIR:
    bars = []
    for i, evs in enumerate(events_per_bar):
        bar = Bar(index=i)
        for slot, notes, shape in evs:
            bar.events.append(
                TabEvent(
                    slot=slot,
                    dur_slots=4,
                    notes=[
                        TabNote(string=s, fret=f, midi=TUNING[s - 1] + capo + f, role=r)
                        for s, f, r in notes
                    ],
                    shape=Shape(id="x", **shape),
                    cost=EventCost(phys=0, music=0, move=0),
                )
            )
        bars.append(bar)
    return TabIR(
        leadsheet_sha="t",
        profile=HandProfile(max_span_mm=span),
        level=1,
        capo=capo,
        tuning=TUNING,
        tempo_bpm=60.0,  # one beat (4 slots) = 1 s
        bars=bars,
        summary=TabSummary(
            total_cost=0,
            max_span_mm=0,
            fast_moves=fast_moves,
            melody_coverage=1,
            chord_coverage=0,
            difficulty=0,
        ),
    )


def test_components_by_hand() -> None:
    # bar 0: two events; bar 1: one barre event. The notes span slots 0..20 = 5 s at 60 bpm.
    tab = tab_of(
        [
            [
                (0, [(1, 3, "melody")], dict(fingers=1, span_mm=0.0, position_fret=3)),
                (
                    4,
                    [(1, 5, "melody"), (5, 0, "bass")],
                    dict(fingers=1, span_mm=0.0, position_fret=5),
                ),
            ],
            [
                (
                    16,
                    [(1, 1, "melody"), (2, 1, "harmony"), (6, 1, "bass")],
                    dict(fingers=1, barre=1, span_mm=50.0, position_fret=1),
                )
            ],
        ],
        fast_moves=1,
    )
    c = components(tab)
    seconds = 20 / 4  # slots 0..20 at 60 bpm, 4 slots per beat
    assert c["span"] == pytest.approx(0.5)
    assert c["fingers"] == pytest.approx(1 / 4)
    assert c["barres"] == pytest.approx(1 / 2)
    assert c["fast"] == pytest.approx(1 / seconds)
    assert c["position"] == pytest.approx((3 + 5 + 1) / 3 / 12)
    assert c["density"] == pytest.approx(6 / seconds / 8)
    assert difficulty(tab) == pytest.approx(sum(c.values()) / 6)  # all weights 1


def test_weights_change_the_mean() -> None:
    tab = tab_of([[(0, [(1, 3, "melody")], dict(fingers=1, span_mm=0.0, position_fret=3))]])
    only_pos = DifficultyWeights(span=0, fingers=0, barres=0, fast=0, position=1, density=0)
    assert difficulty(tab, only_pos) == pytest.approx(3 / 12)
    zero = DifficultyWeights(span=0, fingers=0, barres=0, fast=0, position=0, density=0)
    assert difficulty(tab, zero) == 0.0


def test_empty_tab_is_zero() -> None:
    tab = tab_of([[]])
    assert components(tab) == dict.fromkeys(components(tab), 0.0)
    assert difficulty(tab) == 0.0


def test_more_notes_and_wider_shapes_are_harder() -> None:
    easy = tab_of([[(0, [(1, 0, "melody")], dict(fingers=0, span_mm=0.0, position_fret=0))]])
    hard = tab_of(
        [[(0, [(1, 5, "melody"), (4, 7, "bass")], dict(fingers=2, span_mm=60.0, position_fret=5))]]
    )
    assert difficulty(easy) < difficulty(hard)


def test_default_weights_load() -> None:
    w = load_weights()
    assert set(w.model_dump()) == {"span", "fingers", "barres", "fast", "position", "density"}
