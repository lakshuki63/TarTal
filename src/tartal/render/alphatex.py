"""Tab IR -> alphaTex for alphaTab **1.9.0** (pinned; see ``ALPHATAB_VERSION``).

Syntax verified against the alphaTab 1.9.0 docs (alphatab.net/docs/alphatex, read 2026-12-12) and
checked with alphaTab's own ``AlphaTexImporter`` (``scripts/check_alphatex.mjs``):

    \\title "Song"                      score metadata, top of file, before the first bar
    \\track ("Guitar" "Gtr.")           first track/staff are implicit; named here for clarity
    \\staff {score tabs}                standard notation + tab
    \\tuning (E4 B3 G3 D3 A2 E2)        staff metadata, string 1 (high E) first
    \\capo 2                            staff metadata (only written when capo > 0)
    \\ts (4 4) \\tempo 120               BAR metadata, at the start of the first bar
    \\tempo 86.53                      tempo map (render/tempo.py): bar-start tempo, decimals ok
    3.2.4 {tempo 92}                   mid-bar tempo change: beat effect, whole bpm only
    \\ts (1 4) \\tempo 67.42 r.4 |      lead-in rest bar as long as the audio before the first
                                       downbeat, so playback time = song time
    \\section "P1"                      bar metadata, at the start of the bar it marks
    3.2.4                              fret.string.duration (string 1 = high E, like the Tab IR)
    (3.2 0.5).8                        several notes on one beat
    r.4                                rest
    3.2.4 {d}                          dotted beat: effects block after the duration
    -.2.8   (-.2 -.5).8                tie: fret "-" continues the previous note on that string,
                                       also across a bar line and on open strings
    |                                  bar line (ends every bar)

Techniques (stage 6, Indian ornaments; checked the same way, 0 diagnostics):

    3.3{sl}.4 5.3.4                    slide_to: legato slide into the next note on that string,
                                       on the note's last piece (also on a tie: -.3{sl}.4)
    3.3{v}.4                           vibrato, on the note's first piece
    3.3{b (0 2)}.4                     bend:<cents> in quarter tones (50 c each, 1..8), first piece
    5.3.16 {gr} 3.3.4                  grace:<fret>: a grace beat (same string) before the note

Since alphaTex 1.7 the old "." section separators are optional and are not written.
Durations: Tab IR slots are 16ths (subdiv 4); a length is split greedily into the largest value
that fits (whole, dotted half, half, dotted quarter, quarter, dotted eighth, eighth, 16th) and the
pieces are tied. Gaps become rests; notes crossing a bar line are tied into the next bar.
"""

from __future__ import annotations

from dataclasses import dataclass

from tartal.schema import TabEvent, TabIR

from .tempo import tempo_map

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
    start: int  # slot
    length: int  # slots
    notes: tuple[tuple[int, int], ...]  # (string, fret); empty = rest
    tied: bool  # continues the previous piece's notes
    techs: tuple[str | None, ...] = ()  # technique per note (aligned with ``notes``)
    last: bool = True  # the last piece of its event (slides go here)


def _bend_quarters(tech: str) -> int:
    return max(1, min(8, round(int(tech.split(":")[1]) / 50)))


def _note_effect(tech: str | None, first: bool, last: bool) -> str:
    if tech is None:
        return ""
    if tech == "slide_to" and last:
        return "{sl}"
    if tech == "vibrato" and first:
        return "{v}"
    if tech.startswith("bend:") and first:
        return f"{{b (0 {_bend_quarters(tech)})}}"
    return ""


def _beat(
    notes: tuple[tuple[int, int], ...],
    tied: bool,
    value: int,
    dotted: bool,
    tempo: str | None = None,
    techs: tuple[str | None, ...] = (),
    last: bool = False,
) -> str:
    if not notes:
        body = "r"
    else:
        techs = techs or (None,) * len(notes)
        parts = [
            f"{'-' if tied else f}.{s}{_note_effect(t, not tied, last)}"
            for (s, f), t in zip(notes, techs, strict=True)
        ]
        body = parts[0] if len(parts) == 1 else "(" + " ".join(parts) + ")"
    effects = (["d"] if dotted else []) + ([f"tempo {tempo}"] if tempo else [])
    return f"{body}.{value}" + (" {" + " ".join(effects) + "}" if effects else "")


def _pieces_by_bar(tab: TabIR, cuts: frozenset[int] = frozenset()) -> list[list[_Piece]]:
    """Cut the event timeline into per-bar pieces (rests for gaps, ties across bar lines and at
    the ``cuts`` slots, where a tempo change needs a beat to start)."""
    bar_len = tab.time_sig[0] * tab.subdiv * 4 // tab.time_sig[1]
    n_bars = max(1, len(tab.bars))
    events: list[TabEvent] = sorted((e for b in tab.bars for e in b.events), key=lambda e: e.slot)
    timeline: list[tuple[int, int, tuple[tuple[int, int], ...], tuple[str | None, ...]]] = []
    for i, e in enumerate(events):
        end = e.slot + e.dur_slots
        if i + 1 < len(events):
            end = min(end, events[i + 1].slot)
        if end > e.slot:
            ns = sorted(e.notes, key=lambda n: (n.string, n.fret))
            notes = tuple((n.string, n.fret) for n in ns)
            timeline.append((e.slot, end, notes, tuple(n.technique for n in ns)))
    if timeline:
        n_bars = max(n_bars, (timeline[-1][1] - 1) // bar_len + 1)

    bars: list[list[_Piece]] = [[] for _ in range(n_bars)]
    cursor = 0
    for start, end, notes, techs in [*timeline, (n_bars * bar_len, n_bars * bar_len, (), ())]:
        _emit(bars, bar_len, cursor, start, (), False, cuts)  # rest before the event
        _emit(bars, bar_len, start, end, notes, False, cuts, techs)
        cursor = max(cursor, end)
    return bars


def _emit(
    bars: list[list[_Piece]],
    bar_len: int,
    start: int,
    end: int,
    notes: tuple[tuple[int, int], ...],
    tied: bool,
    cuts: frozenset[int] = frozenset(),
    techs: tuple[str | None, ...] = (),
) -> None:
    pos = start
    while pos < end:
        bar = pos // bar_len
        stop = min([end, (bar + 1) * bar_len, *(c for c in cuts if pos < c < end)])
        bars[bar].append(_Piece(pos, stop - pos, notes, tied and bool(notes), techs, stop == end))
        tied = True
        pos = stop


def format_tempo(bpm: float) -> str:
    """Tempo with up to 2 decimals (alphaTab 1.9.0 takes decimal tempos), no trailing zeros."""
    return f"{bpm:.2f}".rstrip("0").rstrip(".")


LEAD_IN_MIN_S = 0.05
LEAD_IN_BEAT_S = 0.6  # aim for ~100 bpm quarter rests in the lead-in bar


def lead_in(start_s: float | None) -> tuple[int, float] | None:
    """(quarter rests, bpm) of a rest bar lasting exactly ``start_s``, or None if too short."""
    if start_s is None or start_s < LEAD_IN_MIN_S:
        return None
    n = max(1, round(start_s / LEAD_IN_BEAT_S))
    return n, round(n * 60.0 / start_s, 2)


def _graces(p: _Piece) -> list[str]:
    """Grace beats (``grace:<fret>``) to play just before the piece, same string."""
    return [
        f"{t.split(':')[1]}.{s}.16 {{gr}}"
        for (s, _), t in zip(p.notes, p.techs, strict=False)
        if t is not None and t.startswith("grace:")
    ]


def render_alphatex(tab: TabIR, title: str = "", with_lead_in: bool = True) -> str:
    """alphaTex text for the tab (one guitar track, standard notation + tab).

    ``with_lead_in``: start with a rest bar as long as the audio before the first downbeat
    (``tab.start_s``), so playback time 0 is the song's time 0.
    """
    lines: list[str] = []
    if title:
        lines.append(f"\\title {_quote(title)}")
    lines.append('\\track ("Guitar" "Gtr.")')
    lines.append("\\staff {score tabs}")
    lines.append("\\tuning (" + " ".join(midi_name(m) for m in tab.tuning) + ")")
    if tab.capo:
        lines.append(f"\\capo {tab.capo}")

    intro = lead_in(tab.start_s) if with_lead_in else None
    if intro is not None:
        n, bpm = intro
        lines.append(f"\\ts ({n} 4) \\tempo {format_tempo(bpm)} " + " ".join(["r.4"] * n) + " |")
    sections = {b.index: b.section for b in tab.bars}
    changes = dict(tempo_map(tab))  # slot -> bpm: playback follows the song's beats
    bar_len = tab.time_sig[0] * tab.subdiv * 4 // tab.time_sig[1]
    prev_section: str | None = None
    for i, pieces in enumerate(_pieces_by_bar(tab, frozenset(changes))):
        meta: list[str] = []
        if i == 0:
            meta.append(f"\\ts ({tab.time_sig[0]} {tab.time_sig[1]})")
        if i * bar_len in changes:  # a change on the downbeat: bar metadata
            meta.append(f"\\tempo {format_tempo(changes[i * bar_len])}")
        section = sections.get(i)
        if section is not None and section != prev_section:
            meta.append(f"\\section {_quote(section)}")
            prev_section = section
        beats = []
        for p in pieces:
            change = changes.get(p.start) if p.start % bar_len else None  # mid-bar: beat effect
            if not p.tied:
                beats += _graces(p)
            durs = split_duration(p.length, tab.subdiv)
            for j, (value, dotted) in enumerate(durs):
                tempo = format_tempo(change) if change is not None and j == 0 else None
                last = p.last and j == len(durs) - 1
                beats.append(_beat(p.notes, p.tied or j > 0, value, dotted, tempo, p.techs, last))
        lines.append(" ".join(meta + beats) + " |")
    return "\n".join(lines) + "\n"
