"""Stage 5 done-when: level monotonicity, level-1 limits, capo search, span sanity.

Real songs: every lead sheet cached in ``data/cache`` (local only; skipped in CI where there is
none). Written reason for "<=": a harder level that finds nothing more to play may tie. Golden has
no chords (one ``N`` span), so levels 3 and 4 add nothing; S03's "melody" (instrumental clip) is an
unbroken run of 16ths, so level 3 has no free 8ths for fills and plays what level 2 plays.
"""

from __future__ import annotations

import itertools
from itertools import pairwise
from pathlib import Path

import pytest

from tartal.arrange.arranger import arrange
from tartal.arrange.capo import CAPOS, search_capo
from tartal.eval.timing import beat_starts, slot_time
from tartal.hand.levels import level_config
from tartal.render.tempo import MAX_ERR_S
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

PROFILE = HandProfile(max_span_mm=100.0, scale_length_mm=648.0)
CACHE = Path(__file__).parents[3] / "data" / "cache"
REAL = sorted(CACHE.glob("*/leadsheet@1.0.json")) if CACHE.exists() else []


def events_of(tab: TabIR):
    return [e for b in tab.bars for e in b.events]


def has_chords(ls: LeadSheet) -> bool:
    return any(c.label != "N" for c in ls.chords)


def n_notes(tab: TabIR) -> int:
    return sum(len(e.notes) for e in events_of(tab))


def assert_monotone(ls: LeadSheet, profile: HandProfile = PROFILE) -> list[float]:
    """difficulty(L1) < ... < L5. Written reason for "<=": the harder level found nothing more to
    play (no chords, or a melody with no free 8ths for fills): then a tie (+-0.001) is allowed."""
    tabs = [arrange(ls, profile, k) for k in range(1, 6)]
    d = [t.summary.difficulty for t in tabs]
    for k in range(4):
        msg = f"difficulty L{k + 1}={d[k]:.4f} vs L{k + 2}={d[k + 1]:.4f}"
        if has_chords(ls) and n_notes(tabs[k + 1]) > n_notes(tabs[k]):
            assert d[k] < d[k + 1], msg
        else:
            assert d[k] <= d[k + 1] + 1e-3, msg
    assert d[0] < d[4]
    return d


# --- level monotonicity ---------------------------------------------------------------------------


def test_monotone_on_the_synthetic_song(song) -> None:
    assert_monotone(song)


def test_monotone_on_the_golden_clip(golden_ls) -> None:
    assert not has_chords(golden_ls)  # the reason "<=" is allowed for golden
    d = assert_monotone(golden_ls)
    assert d[0] < d[4]


@pytest.mark.skipif(not REAL, reason="no cached lead sheets (data/ is local only)")
@pytest.mark.parametrize("path", REAL, ids=lambda p: p.parent.name[:8])
def test_monotone_on_real_songs(path: Path) -> None:
    ls = LeadSheet.model_validate_json(path.read_text(encoding="utf-8"))
    assert_monotone(ls)


# --- level 1 limits -------------------------------------------------------------------------------


def test_level_1_limits(song, golden_ls) -> None:
    real = [LeadSheet.model_validate_json(p.read_text(encoding="utf-8")) for p in REAL]
    for ls in (song, golden_ls, *real):
        for capo in ("auto", 0, 4):
            tab = arrange(ls, PROFILE, 1, ArrangeOptions(capo=capo))
            for e in events_of(tab):
                assert e.shape.barre is None, "level 1 never uses a barre"
                assert e.shape.fingers <= level_config(1).max_fingers
                for n in e.notes:
                    assert n.fret <= 5, f"fret {n.fret} > 5 (relative to capo {tab.capo})"
                    if n.role == "melody":
                        assert n.string in (1, 2, 3)
                    if n.role == "bass":
                        assert n.fret == 0 and n.string in (4, 5, 6)
                assert all(n.role != "harmony" for n in e.notes)
            # no two melody onsets closer than min_note_s on the tab's own timeline
            starts = beat_starts(tab)
            mel = sorted(e.slot for e in events_of(tab) if any(n.role == "melody" for n in e.notes))
            times = [slot_time(tab, s, starts) for s in mel]
            gap = min((b - a for a, b in pairwise(times)), default=1.0)
            # merged on the song's beat times; playback is within MAX_ERR_S of them at each end
            tol = 2 * MAX_ERR_S
            assert gap >= level_config(1).min_note_s - tol, f"melody onsets {gap:.3f} s apart"


# --- capo search ----------------------------------------------------------------------------------


@pytest.mark.parametrize("level", [1, 3, 5])
def test_capo_search_is_in_range_and_beats_capo_0(song, golden_ls, level) -> None:
    for ls in (song, golden_ls):
        capo, tab, costs = search_capo(ls, PROFILE, level)
        assert capo in CAPOS and tab.capo == capo
        assert sorted(costs) == list(CAPOS)
        assert tab.summary.capo_auto and tab.summary.capo_costs == costs
        assert costs[capo] == min(costs.values())
        forced = arrange(ls, PROFILE, level, ArrangeOptions(capo=0))
        assert forced.summary.total_cost >= tab.summary.total_cost
        assert forced.summary.total_cost == pytest.approx(costs[0])
        assert forced.summary.capo_costs is None and not forced.summary.capo_auto
        TabIR.model_validate_json(tab.model_dump_json())


def test_capo_search_ties_go_to_the_lowest_capo(make_ls) -> None:
    empty = make_ls()  # nothing to play: every capo costs 0
    capo, _, costs = search_capo(empty, PROFILE, 1)
    assert set(costs.values()) == {0.0} and capo == 0


def test_capo_search_needs_a_capo(song) -> None:
    with pytest.raises(ValueError):
        search_capo(song, PROFILE, 1, capos=())


def test_auto_capo_is_deterministic(song) -> None:
    a = arrange(song, PROFILE, 3).model_dump_json()
    assert a == arrange(song, PROFILE, 3).model_dump_json()


# --- smaller hand never gives more wide shapes ---------------------------------------------

SPANS = (130.0, 115.0, 100.0, 90.0, 80.0, 70.0)
THRESHOLDS = (40.0, 60.0, 70.0, 80.0, 90.0, 100.0)


@pytest.mark.parametrize("level", [3, 4, 5])
def test_smaller_span_never_more_shapes_over_that_span(song, golden_ls, level) -> None:
    for ls in (song, golden_ls):
        counts = []
        for span in SPANS:
            prof = HandProfile(max_span_mm=span, scale_length_mm=648.0)
            tab = arrange(ls, prof, level, ArrangeOptions(capo=0))
            spans = [e.shape.span_mm for e in events_of(tab)]
            assert max(spans, default=0.0) <= span
            counts.append([sum(s > t for s in spans) for t in THRESHOLDS])
        for big, small in itertools.pairwise(counts):
            assert all(s <= b for s, b in zip(small, big, strict=True)), (counts, level)


def test_voicings_for_a_smaller_hand_are_a_subset() -> None:
    from tartal.hand.shapes import voicings

    cfg = level_config(5)
    for chord, root, mel in [((0, 4, 7), 0, 76), ((9, 0, 4), 9, 72), ((5, 9, 0), 5, 77)]:
        prev: set | None = None
        for span in SPANS:
            prof = HandProfile(max_span_mm=span, scale_length_mm=648.0)
            got = {v.notes for v in voicings(chord, root, mel, prof.tuning, 0, cfg, profile=prof)}
            if prev is not None:
                assert got <= prev
            prev = got
