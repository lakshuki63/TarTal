"""One section at another level or texture (stage 11): only that section changes."""

from __future__ import annotations

from itertools import pairwise

import pytest

from tartal.arrange.arranger import arrange
from tartal.arrange.events import section_at
from tartal.hand.levels import level_config
from tartal.hand.rules import check
from tartal.schema import ArrangeOptions, HandProfile, SectionOverride, TabIR

HAND = HandProfile()


def _by_section(tab: TabIR, ls) -> dict[str, list]:
    out: dict[str, list] = {}
    for b in tab.bars:
        for e in b.events:
            notes = [(n.string, n.fret, n.technique) for n in e.notes]
            out.setdefault(section_at(ls, e.slot) or "", []).append((e.slot, notes))
    return out


@pytest.mark.parametrize(("base", "own"), [(3, 1), (1, 4), (5, 2)])
@pytest.mark.parametrize("ids", [["P2"], ["P1", "P3"], ["P4"]])
@pytest.mark.parametrize("name", ["golden_ls", "song"])
def test_only_the_chosen_sections_change(request, name, base, own, ids) -> None:
    ls = request.getfixturevalue(name)
    overrides = {s: SectionOverride(level=own) for s in ids}
    before = arrange(ls, HAND, base, ArrangeOptions(capo=2))
    tab = arrange(ls, HAND, base, ArrangeOptions(capo=2, overrides=overrides))
    TabIR.model_validate_json(tab.model_dump_json())
    a, b = _by_section(before, ls), _by_section(tab, ls)
    for s in a:
        assert (a[s] == b[s]) is (s not in ids), s

    events = [e for bar in tab.bars for e in bar.events]
    for e, after in pairwise(events):
        assert e.slot + e.dur_slots <= after.slot  # no overlap where two levels meet
    for e in events:
        cfg = level_config(own if section_at(ls, e.slot) in ids else base)
        assert check([(n.string, n.fret) for n in e.notes], 2, HAND, cfg) == []


def test_every_section_overridden_is_close_to_that_level(golden_ls) -> None:
    every = {s.id: SectionOverride(level=1) for s in golden_ls.sections}
    mixed = arrange(golden_ls, HAND, 4, ArrangeOptions(capo=0, overrides=every))
    level1 = arrange(golden_ls, HAND, 1, ArrangeOptions(capo=0))
    assert _by_section(mixed, golden_ls) == _by_section(level1, golden_ls)
    assert mixed.summary.total_cost == pytest.approx(level1.summary.total_cost, abs=1e-3)


def test_texture_override_and_capo_search(song) -> None:
    options = ArrangeOptions(overrides={"P2": SectionOverride(texture="melody")})
    tab = arrange(song, HAND, 3, options)
    assert tab.summary.capo_auto
    for b in tab.bars:
        for e in b.events:
            if section_at(song, e.slot) == "P2":
                assert [n.role for n in e.notes] == ["melody"]
    assert any(n.role != "melody" for b in tab.bars for e in b.events for n in e.notes)


def test_empty_and_unknown_overrides(golden_ls) -> None:
    plain = arrange(golden_ls, HAND, 2, ArrangeOptions(capo=0))
    same = ArrangeOptions(capo=0, overrides={"P1": SectionOverride()})
    assert arrange(golden_ls, HAND, 2, same) == plain
    with pytest.raises(ValueError, match="P99"):
        arrange(
            golden_ls,
            HAND,
            2,
            ArrangeOptions(capo=0, overrides={"P99": SectionOverride(level=1)}),
        )
