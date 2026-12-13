from __future__ import annotations

import os
from pathlib import Path

import pytest

from tartal.arrange.arranger import arrange
from tartal.render.alphatex import (
    ALPHATAB_VERSION,
    format_tempo,
    lead_in,
    midi_name,
    render_alphatex,
    split_duration,
)
from tartal.schema import (
    ArrangeOptions,
    Bar,
    EventCost,
    HandProfile,
    LeadSheet,
    Shape,
    TabEvent,
    TabIR,
    TabNote,
    TabSummary,
)

GOLDEN_DIR = Path(__file__).parents[2] / "golden"
TUNING = [64, 59, 55, 50, 45, 40]


def ev(slot: int, dur: int, *notes: tuple[int, int], capo: int = 0) -> TabEvent:
    return TabEvent(
        slot=slot,
        dur_slots=dur,
        notes=[
            TabNote(
                string=s, fret=f, role="melody" if i == 0 else "bass", midi=TUNING[s - 1] + capo + f
            )
            for i, (s, f) in enumerate(notes)
        ],
        shape=Shape(id="melody", fingers=1, span_mm=0.0, position_fret=0),
        cost=EventCost(phys=0, music=0, move=0),
    )


def tab(bars: list[Bar], capo: int = 0, ts: tuple[int, int] = (4, 4)) -> TabIR:
    return TabIR(
        leadsheet_sha="x",
        profile=HandProfile(),
        level=1,
        capo=capo,
        tuning=TUNING,
        tempo_bpm=92.4,
        time_sig=ts,
        bars=bars,
        summary=TabSummary(
            total_cost=0,
            max_span_mm=0,
            fast_moves=0,
            melody_coverage=1,
            chord_coverage=0,
            difficulty=0,
        ),
    )


@pytest.mark.parametrize(
    ("slots", "pieces"),
    [
        (1, [(16, False)]),
        (2, [(8, False)]),
        (3, [(8, True)]),
        (4, [(4, False)]),
        (5, [(4, False), (16, False)]),
        (6, [(4, True)]),
        (7, [(4, True), (16, False)]),
        (12, [(2, True)]),
        (16, [(1, False)]),
        (20, [(1, False), (4, False)]),
    ],
)
def test_split_duration(slots, pieces) -> None:
    assert split_duration(slots) == pieces


def test_split_duration_rejects_zero() -> None:
    with pytest.raises(ValueError):
        split_duration(0)


def test_midi_names() -> None:
    assert [midi_name(m) for m in TUNING] == ["E4", "B3", "G3", "D3", "A2", "E2"]
    assert midi_name(61) == "C#4"


def test_header_and_first_bar_metadata() -> None:
    text = render_alphatex(
        tab([Bar(index=0, section="P1", events=[ev(0, 16, (2, 1), capo=2)])], capo=2),
        title='My "Song"',
    )
    lines = text.splitlines()
    assert lines[0] == '\\title "My \\"Song\\""'
    assert '\\track ("Guitar" "Gtr.")' in lines and "\\staff {score tabs}" in lines
    assert "\\tuning (E4 B3 G3 D3 A2 E2)" in lines and "\\capo 2" in lines
    assert lines[-1] == '\\ts (4 4) \\tempo 92.4 \\section "P1" 1.2.1 |'


def test_no_capo_line_without_capo() -> None:
    assert "\\capo" not in render_alphatex(tab([Bar(index=0, events=[ev(0, 4, (1, 0))])]))


def test_rests_fill_gaps_and_bar_end() -> None:
    text = render_alphatex(tab([Bar(index=0, events=[ev(4, 4, (1, 3)), ev(12, 2, (1, 5))])]))
    assert text.splitlines()[-1] == "\\ts (4 4) \\tempo 92.4 r.4 3.1.4 r.4 5.1.8 r.8 |"


def test_chords_and_dotted() -> None:
    text = render_alphatex(
        tab([Bar(index=0, events=[ev(0, 6, (1, 3), (5, 0)), ev(6, 10, (2, 1))])])
    )
    assert text.splitlines()[-1].endswith("(3.1 0.5).4 {d} 1.2.2 -.2.8 |")


def test_tie_across_bar_line() -> None:
    bars = [Bar(index=0, events=[ev(12, 8, (1, 0), (6, 0))]), Bar(index=1)]
    last2 = render_alphatex(tab(bars)).splitlines()[-2:]
    assert last2[0].endswith("r.2 {d} (0.1 0.6).4 |")
    assert last2[1] == "(-.1 -.6).4 r.2 {d} |"


def test_section_marker_only_on_change() -> None:
    bars = [
        Bar(index=i, section=s, events=[ev(i * 8, 8, (1, 0))])
        for i, s in enumerate(["P1", "P1", "P2"])
    ]
    text = render_alphatex(tab(bars, ts=(2, 4)))
    assert text.count('\\section "P1"') == 1 and text.count('\\section "P2"') == 1
    assert "\\ts (2 4)" in text


def test_empty_tab_is_one_bar_of_rest() -> None:
    assert render_alphatex(tab([])).splitlines()[-1] == "\\ts (4 4) \\tempo 92.4 r.1 |"


def test_pinned_version() -> None:
    assert ALPHATAB_VERSION == "1.9.0"


def test_golden_level3_alphatex() -> None:
    """Golden clip, level 3, average hand, capo 0. TARTAL_UPDATE_GOLDEN=1 rewrites the file."""
    ls = LeadSheet.model_validate_json((GOLDEN_DIR / "golden.leadsheet.json").read_text("utf-8"))
    text = render_alphatex(arrange(ls, HandProfile(), 3, ArrangeOptions(capo=0)), title="golden")
    path = GOLDEN_DIR / "golden.level3.alphatex"
    if os.environ.get("TARTAL_UPDATE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8", newline="\n")
    assert text == path.read_text(encoding="utf-8")


# --- tempo map (stage 5): playback follows the song's real timing --------------------------------


def test_tempo_written_on_every_bar_where_it_changes() -> None:
    bars = [
        Bar(index=0, tempo_bpm=86.5, events=[ev(0, 16, (1, 0))]),
        Bar(index=1, tempo_bpm=86.5, events=[ev(16, 16, (1, 0))]),
        Bar(index=2, tempo_bpm=90.25, events=[ev(32, 16, (1, 0))]),
    ]
    lines = render_alphatex(tab(bars)).splitlines()[-3:]
    assert lines[0].startswith("\\ts (4 4) \\tempo 86.5 ")
    assert "\\tempo" not in lines[1]
    assert lines[2].startswith("\\tempo 90.25 ")


def test_bars_without_tempo_use_the_song_tempo() -> None:
    bars = [Bar(index=0), Bar(index=1, tempo_bpm=92.4), Bar(index=2, tempo_bpm=100.0)]
    lines = render_alphatex(tab(bars)).splitlines()[-3:]
    assert "\\tempo 92.4" in lines[0] and "\\tempo" not in lines[1]
    assert lines[2].startswith("\\tempo 100 ")


@pytest.mark.parametrize(("bpm", "text"), [(86.0, "86"), (85.714, "85.71"), (120.5, "120.5")])
def test_format_tempo(bpm: float, text: str) -> None:
    assert format_tempo(bpm) == text


def test_lead_in_bar_lasts_until_the_first_downbeat() -> None:
    t = tab([Bar(index=0, events=[ev(0, 16, (1, 0))])])
    t.start_s = 0.89
    lines = render_alphatex(t).splitlines()
    assert lines[-2] == "\\ts (1 4) \\tempo 67.42 r.4 |"  # 1 quarter at 67.42 bpm = 0.89 s
    assert lines[-1].startswith("\\ts (4 4) \\tempo 92.4 ")
    assert "r.4 |" not in render_alphatex(t, with_lead_in=False)


@pytest.mark.parametrize(("start", "want"), [(None, None), (0.02, None), (3.0, (5, 100.0))])
def test_lead_in_shape(start, want) -> None:
    assert lead_in(start) == want
