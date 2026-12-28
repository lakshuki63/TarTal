"""The agent's tools: arguments are checked and clamped, results are facts from the tab."""

from __future__ import annotations

import pytest

from tartal.agent.tools import (
    TEXTURES,
    TOOLS,
    ToolError,
    change_settings,
    changed_bars,
    describe_change,
    explain_shape,
    practice_plan,
    practice_units,
    song_context,
)
from tartal.schema import ChatParams, SectionOverride
from tartal.schema.profile import Texture

NOTHING = {"sections": None, "level": None, "texture": None, "capo": None, "span_mm": None}


def test_schemas_are_strict() -> None:
    for t in TOOLS:
        assert t.schema["additionalProperties"] is False
        assert t.schema["required"] == list(t.schema["properties"])
    assert set(TEXTURES) == set(Texture.__args__)


def test_one_part_easier(ls, params) -> None:
    c = change_settings(NOTHING | {"sections": ["P3"], "level": 2}, params, ls)
    assert c.params == params.model_copy(update={"parts": {"P3": SectionOverride(level=2)}})
    assert c.notes == [] and params.parts == {}


def test_whole_song_replaces_the_parts(ls, params) -> None:
    params.parts = {
        "P1": SectionOverride(level=1, texture="melody"),
        "P2": SectionOverride(level=5),
    }
    c = change_settings(NOTHING | {"level": 2}, params, ls)
    assert c.params.level == 2
    assert c.params.parts == {"P1": SectionOverride(texture="melody")}
    every = [s.id for s in ls.sections]
    assert change_settings(NOTHING | {"level": 2, "sections": every}, params, ls) == c


def test_a_part_back_at_the_songs_level_is_not_special(ls, params) -> None:
    params.parts = {"P2": SectionOverride(level=1)}
    c = change_settings(NOTHING | {"sections": ["P2"], "level": 3}, params, ls)
    assert c.params.parts == {}


@pytest.mark.parametrize(
    ("args", "name", "want"),
    [
        ({"level": 9}, "level", 5),
        ({"level": 0}, "level", 1),
        ({"capo": 12}, "capo", 7),
        ({"capo": -1}, "capo", 0),
        ({"span_mm": 20}, "span", 60),
        ({"span_mm": 400.5}, "span", 150),
    ],
)
def test_out_of_range_is_clamped_and_said(ls, params, args, name, want) -> None:
    c = change_settings(NOTHING | args, params, ls)
    assert getattr(c.params, name) == want
    assert len(c.notes) == 1 and "does not exist" in c.notes[0]


@pytest.mark.parametrize(
    "args",
    [
        {"sections": ["P99"]},
        {"sections": []},
        {"sections": "P1"},
        {"level": "easy"},
        {"texture": "strumming"},
        {"capo": "high"},
        {"span_mm": float("nan")},
        {"notes": "3.2.8"},
    ],
)
def test_anything_else_is_refused(ls, params, args) -> None:
    with pytest.raises(ToolError):
        change_settings(NOTHING | args, params, ls)


def test_change_summary(ls, params, tab, tab_for) -> None:
    after = params.model_copy(update={"parts": {"P2": SectionOverride(level=1)}})
    new = tab_for(ls, after)
    bars = changed_bars(tab, new)
    assert bars and set(bars) <= set(range(9, 17))  # P2 = bars 9 to 16
    text = describe_change(tab, new)
    assert text.startswith("Bars changed: 9-") and "Capo: 2 (as before)" in text
    assert describe_change(tab, tab).startswith("Nothing changed")


def test_explain_shape(ls, params, tab) -> None:
    text = explain_shape({"bar": 12}, params, tab)
    assert text.startswith("Bar 12, part 2, level 3, capo 2.")
    widest = max(e.shape.span_mm for e in tab.bars[11].events)
    assert f"{round(widest)} mm" in text or "never two different frets" in text
    params.parts = {"P2": SectionOverride(level=1)}
    assert "level 1" in explain_shape({"bar": 12}, params, tab)
    for bar in (0, 999):
        with pytest.raises(ToolError, match="There is no bar"):
            explain_shape({"bar": bar}, params, tab)


@pytest.mark.parametrize("days", [1, 2, 3, 7, 30])
def test_practice_plan_covers_every_day_and_bar(ls, tab, days) -> None:
    lines = practice_plan({"days": days}, ls, tab).splitlines()
    covered: list[int] = []
    for line in lines[1:]:
        if line.startswith("Day"):
            a, _, b = line.split(":")[0].split(" ")[1].partition("-")
            covered += range(int(a), int(b or a) + 1)
    assert covered == list(range(1, days + 1))
    assert "whole song" in lines[-1]


def test_practice_units_cover_every_part_once(ls, tab) -> None:
    units = practice_units(ls, tab)
    assert sorted(p for u in units for p in u.parts) == ["P1", "P2", "P3", "P4"]  # P5 is a rest
    assert [u.difficulty for u in units] == sorted((u.difficulty for u in units), reverse=True)
    assert all(set(u.hard_bars) <= set(u.bars) for u in units)


def test_practice_plan_clamps(ls, tab) -> None:
    assert "goes from 1 to 30" in practice_plan({"days": 90}, ls, tab)


def test_context_has_settings_but_no_notes(ls, params, tab) -> None:
    params = ChatParams(**params.model_dump() | {"parts": {"P2": {"level": 1}}})
    text = song_context(ls, params, tab)
    assert "level 3" in text and "P2: bars 9-16, A" in text and "own level 1" in text
    assert ls.audio.sha256 not in text and "\\" not in text
