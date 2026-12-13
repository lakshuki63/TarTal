"""Tab IR -> alphaTex for alphaTab **1.9.0** (pinned; see ``ALPHATAB_VERSION``).

Syntax verified against the alphaTab 1.9.0 docs (alphatab.net/docs/alphatex, read 2026-12-12) and
checked with alphaTab's own ``AlphaTexImporter`` (``scripts/check_alphatex.mjs``):

    \\title "Song"                      score metadata, top of file, before the first bar
    \\track ("Guitar" "Gtr.")           first track/staff are implicit; named here for clarity
    \\staff {score tabs}                standard notation + tab
    \\tuning (E4 B3 G3 D3 A2 E2)        staff metadata, string 1 (high E) first
    \\capo 2                            staff metadata (only written when capo > 0)
    \\ts (4 4) \\tempo 120               BAR metadata, at the start of the first bar
    \\section "P1"                      bar metadata, at the start of the bar it marks
    3.2.4                              fret.string.duration (string 1 = high E, like the Tab IR)
    (3.2 0.5).8                        several notes on one beat
    r.4                                rest
    3.2.4 {d}                          dotted beat: effects block after the duration
    -.2.8   (-.2 -.5).8                tie: fret "-" continues the previous note on that string,
                                       also across a bar line and on open strings
    |                                  bar line (ends every bar)

Since alphaTex 1.7 the old "." section separators are optional and are not written.
Durations: Tab IR slots are 16ths (subdiv 4); a length is split greedily into the largest value
that fits (whole, dotted half, half, dotted quarter, quarter, dotted eighth, eighth, 16th) and the
pieces are tied. Gaps become rests; notes crossing a bar line are tied into the next bar.
"""

from __future__ import annotations

from dataclasses import dataclass

from tartal.schema import TabEvent, TabIR

ALPHATAB_VERSION = "1.9.0"
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

# (length in 16ths, alphaTex duration, dotted) - largest first; table-driven so a syntax change is
# a one-line fix.
DURATIONS: tuple[tuple[int, int, bool], ...] = (
    (16, 1, False),
    (12, 2, True),
    (8, 2, False),
    (6, 4, True),
    (4, 4, False),
    (3, 8, True),
    (2, 8, False),
    (1, 16, False),
)


def split_duration(slots: int, subdiv: int = 4) -> list[tuple[int, bool]]:
    """Split a length in grid slots into (alphaTex duration, dotted) pieces, largest first."""
    if slots < 1:
        raise ValueError(f"length must be >= 1 slot, got {slots}")
    sixteenths = slots * 4 // subdiv
    out: list[tuple[int, bool]] = []
    left = max(1, sixteenths)
    while left > 0:
        for length, value, dotted in DURATIONS:
            if length <= left:
                out.append((value, dotted))
                left -= length
                break
    return out


def midi_name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass(frozen=True)
class _Piece:
    length: int  # slots
    notes: tuple[tuple[int, int], ...]  # (string, fret); empty = rest
    tied: bool  # continues the previous piece's notes


def _beat(notes: tuple[tuple[int, int], ...], tied: bool, value: int, dotted: bool) -> str:
    if not notes:
        body = "r"
    else:
        parts = [f"{'-' if tied else f}.{s}" for s, f in notes]
        body = parts[0] if len(parts) == 1 else "(" + " ".join(parts) + ")"
    return f"{body}.{value}" + (" {d}" if dotted else "")


def _pieces_by_bar(tab: TabIR) -> list[list[_Piece]]:
    """Cut the event timeline into per-bar pieces (rests for gaps, ties across bar lines)."""
    bar_len = tab.time_sig[0] * tab.subdiv * 4 // tab.time_sig[1]
    n_bars = max(1, len(tab.bars))
    events: list[TabEvent] = sorted((e for b in tab.bars for e in b.events), key=lambda e: e.slot)
    timeline: list[tuple[int, int, tuple[tuple[int, int], ...]]] = []
    for i, e in enumerate(events):
        end = e.slot + e.dur_slots
        if i + 1 < len(events):
            end = min(end, events[i + 1].slot)
        if end > e.slot:
            timeline.append((e.slot, end, tuple(sorted((n.string, n.fret) for n in e.notes))))
    if timeline:
        n_bars = max(n_bars, (timeline[-1][1] - 1) // bar_len + 1)

    bars: list[list[_Piece]] = [[] for _ in range(n_bars)]
    cursor = 0
    for start, end, notes in [*timeline, (n_bars * bar_len, n_bars * bar_len, ())]:
        _emit(bars, bar_len, cursor, start, (), False)  # rest before the event
        _emit(bars, bar_len, start, end, notes, False)
        cursor = max(cursor, end)
    return bars


def _emit(
    bars: list[list[_Piece]],
    bar_len: int,
    start: int,
    end: int,
    notes: tuple[tuple[int, int], ...],
    tied: bool,
) -> None:
    pos = start
    while pos < end:
        bar = pos // bar_len
        stop = min(end, (bar + 1) * bar_len)
        bars[bar].append(_Piece(stop - pos, notes, tied and bool(notes)))
        tied = True
        pos = stop


def render_alphatex(tab: TabIR, title: str = "") -> str:
    """alphaTex text for the tab (one guitar track, standard notation + tab)."""
    lines: list[str] = []
    if title:
        lines.append(f"\\title {_quote(title)}")
    lines.append('\\track ("Guitar" "Gtr.")')
    lines.append("\\staff {score tabs}")
    lines.append("\\tuning (" + " ".join(midi_name(m) for m in tab.tuning) + ")")
    if tab.capo:
        lines.append(f"\\capo {tab.capo}")

    sections = {b.index: b.section for b in tab.bars}
    prev_section: str | None = None
    for i, pieces in enumerate(_pieces_by_bar(tab)):
        meta: list[str] = []
        if i == 0:
            meta += [
                f"\\ts ({tab.time_sig[0]} {tab.time_sig[1]})",
                f"\\tempo {round(tab.tempo_bpm)}",
            ]
        section = sections.get(i)
        if section is not None and section != prev_section:
            meta.append(f"\\section {_quote(section)}")
            prev_section = section
        beats = []
        for p in pieces:
            for j, (value, dotted) in enumerate(split_duration(p.length, tab.subdiv)):
                beats.append(_beat(p.notes, p.tied or j > 0, value, dotted))
        lines.append(" ".join(meta + beats) + " |")
    return "\n".join(lines) + "\n"
