"""What the chat model may do: change settings, explain a bar, plan practice.

Pure functions over (lead sheet, current settings, current tab). The model never sees or writes
notes: ``change_settings`` only returns new settings and the backend runs the arranger. Arguments
are checked here as well as by the provider's schema, because a local model may ignore the schema.
Numbers outside a range are moved to its nearest end and the result says so; anything else that
does not fit is refused with a ``ToolError`` the model can read.

Bars and parts are named as in the player: bar 1 is the first bar, part 3 is section ``P3``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from statistics import mean
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from tartal.eval.difficulty import difficulty
from tartal.schema import Bar, ChatParams, LeadSheet, SectionOverride, TabEvent, TabIR
from tartal.schema.api import SPAN_MM
from tartal.schema.profile import Texture

LEVELS = (1, 5)
CAPOS = (0, 7)
DAYS = (1, 30)
TEXTURES: tuple[Texture, ...] = (
    "auto",
    "melody",
    "melody_open_bass",
    "melody_bass_13",
    "arpeggio",
    "fingerstyle_alt_bass",
    "fingerstyle_full",
)


class ToolError(ValueError):
    """The call cannot be run; the message goes back to the model."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict[str, Any]


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _or_null(description: str, *options: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [*options, {"type": "null"}], "description": description}


REGENERATE = Tool(
    "regenerate",
    "Rearrange the tab with other settings. This is the only way to change the tab. Use null for "
    "everything the player did not ask to change. Returns what changed.",
    _object(
        sections=_or_null(
            'Ids of the parts to change, such as ["P3", "P4"]. null = the whole song. Only level '
            "and texture can differ between parts; capo and span_mm always apply to the whole "
            "song. A level or texture for the whole song replaces the one of every part.",
            {"type": "array", "items": {"type": "string"}},
        ),
        level=_or_null("Difficulty from 1 (easiest) to 5.", {"type": "integer"}),
        texture=_or_null(
            "What is played around the melody. auto = the usual one for the level.",
            {"type": "string", "enum": list(TEXTURES)},
        ),
        capo=_or_null(
            "Capo fret from 0 (no capo) to 7, or auto to search for the easiest.",
            {"type": "integer"},
            {"type": "string", "enum": ["auto"]},
        ),
        span_mm=_or_null(
            f"The player's hand span in millimetres, {SPAN_MM[0]:.0f} to {SPAN_MM[1]:.0f}. "
            "Smaller = fewer stretches.",
            {"type": "number"},
        ),
    ),
)
EXPLAIN_SHAPE = Tool(
    "explain_shape",
    "Facts about how one bar is played and why: stretch, fingers, barre, hand position, hand "
    "moves. Use it for any question about a bar. Does not change the tab.",
    _object(bar={"type": "integer", "description": "Bar number as shown on the tab, from 1."}),
)
PRACTICE_PLAN = Tool(
    "practice_plan",
    "A practice plan for the current tab, hardest parts first, with playing speeds. Does not "
    "change the tab.",
    _object(days={"type": "integer", "description": "Number of days, 1 to 30."}),
)
TOOLS: tuple[Tool, ...] = (REGENERATE, EXPLAIN_SHAPE, PRACTICE_PLAN)


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class RegenerateArgs(_Args):
    sections: list[str] | None = None
    level: int | None = None
    texture: Texture | None = None
    capo: int | Literal["auto"] | None = None
    span_mm: float | None = None


class ExplainArgs(_Args):
    bar: int


class PlanArgs(_Args):
    days: int


A = TypeVar("A", bound=_Args)
N = TypeVar("N", int, float)


def _parse(model: type[A], args: dict[str, Any]) -> A:
    try:
        return model.model_validate(args)
    except ValidationError as e:
        fields = sorted({str(err["loc"][0]) if err["loc"] else "arguments" for err in e.errors()})
        raise ToolError(f"Not valid: {', '.join(fields)}.") from e


def _clamp(name: str, value: N, limits: tuple[N, N], notes: list[str]) -> N:
    out = min(max(value, limits[0]), limits[1])
    if out != value:
        lo, hi = limits
        notes.append(f"{name} {value:g} does not exist; {name} goes from {lo:g} to {hi:g}, so "
                     f"{out:g} was used. Tell the player.")  # fmt: skip
    return out


# regenerate ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Change:
    params: ChatParams
    notes: list[str] = field(default_factory=list)  # what was adjusted, for the model


def change_settings(args: dict[str, Any], params: ChatParams, ls: LeadSheet) -> Change:
    """The settings after a ``regenerate`` call."""
    a = _parse(RegenerateArgs, args)
    notes: list[str] = []
    level = None if a.level is None else _clamp("level", a.level, LEVELS, notes)
    new = params.model_copy(deep=True)
    if a.span_mm is not None:
        new.span = round(_clamp("hand span", a.span_mm, SPAN_MM, notes))
    if a.capo is not None:
        new.capo = "auto" if a.capo == "auto" else _clamp("capo", a.capo, CAPOS, notes)

    known = [s.id for s in ls.sections]
    chosen = known if a.sections is None else a.sections
    if unknown := [s for s in chosen if s not in known]:
        raise ToolError(f"Unknown parts {unknown}. This song has {', '.join(known) or 'no parts'}.")
    if not chosen and a.sections is not None:
        raise ToolError("sections is empty. Name at least one part, or use null for all.")
    whole = set(chosen) == set(known)
    if whole:
        new.level = level or new.level
        new.texture = a.texture or new.texture
    parts = dict(new.parts)
    for s in chosen:
        old = parts.get(s, SectionOverride())
        # for the whole song a new level or texture replaces what the parts had
        parts[s] = SectionOverride(
            level=old.level if level is None else None if whole else level,
            texture=old.texture if a.texture is None else None if whole else a.texture,
        )
    new.parts = {
        s: o
        for s, p in sorted(parts.items(), key=lambda kv: known.index(kv[0]))
        if (o := _differing(p, new)) is not None
    }
    return Change(new, notes)


def _differing(part: SectionOverride, song: ChatParams) -> SectionOverride | None:
    level = None if part.level == song.level else part.level
    texture = None if part.texture == song.texture else part.texture
    return SectionOverride(level=level, texture=texture) if level or texture else None


def _ranges(numbers: Iterable[int]) -> str:
    """[1, 2, 3, 7] -> '1-3, 7'."""
    out: list[list[int]] = []
    for n in sorted(numbers):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


def _played(bar: Bar) -> list[tuple[int, int, tuple[tuple[int, int, str | None], ...]]]:
    return [
        (e.slot, e.dur_slots, tuple((n.string, n.fret, n.technique) for n in e.notes))
        for e in bar.events
    ]


def changed_bars(before: TabIR, after: TabIR) -> list[int]:
    """Bar numbers (from 1) the player has to read again. Another capo changes what the same
    frets sound like, not how they are played, so it does not count by itself."""
    a = {b.index: _played(b) for b in before.bars}
    b = {b.index: _played(b) for b in after.bars}
    return [i + 1 for i in sorted(a.keys() | b.keys()) if a.get(i, []) != b.get(i, [])]


def describe_change(before: TabIR, after: TabIR) -> str:
    """The result of ``regenerate`` for the model, and the reply if the model fails after it."""
    bars = changed_bars(before, after)
    if not bars and before.capo == after.capo:
        return "Nothing changed: these settings give the same tab."
    lines = [
        f"Bars changed: {_ranges(bars) if bars else 'none'} ({len(bars)} of {len(after.bars)})."
    ]
    for name, x, y in (
        ("Capo", before.capo, after.capo),
        ("Widest stretch in the song, mm", *(_widest(t.bars) for t in (before, after))),
        ("Hand moves that are too fast", before.summary.fast_moves, after.summary.fast_moves),
    ):
        lines.append(f"{name}: {y} (as before)." if x == y else f"{name}: {x} before, {y} now.")
    if bars:
        x, y = ([b for b in t.bars if b.index + 1 in bars] for t in (before, after))
        for name, count in (
            ("Widest stretch, mm", _widest),
            ("Notes to play", lambda bs: sum(len(e.notes) for b in bs for e in b.events)),
            (
                "Barre shapes",
                lambda bs: sum(e.shape.barre is not None for b in bs for e in b.events),
            ),
        ):
            lines.append(f"{name}, in the changed bars: {count(x)} before, {count(y)} now.")
    return "\n".join(lines)


def _widest(bars: Sequence[Bar]) -> int:
    return _mm(max((e.shape.span_mm for b in bars for e in b.events), default=0))


def _mm(x: float) -> int:
    return round(x)


# explain_shape ------------------------------------------------------------------------------------


def _effort(e: TabEvent) -> float:
    return e.cost.phys + e.cost.move


def _bar_effort(bar: Bar) -> float:
    return sum(_effort(e) for e in bar.events)


def explain_shape(args: dict[str, Any], params: ChatParams, tab: TabIR) -> str:
    number = _parse(ExplainArgs, args).bar
    if not 1 <= number <= len(tab.bars):
        raise ToolError(f"There is no bar {number}. This tab has bars 1 to {len(tab.bars)}.")
    bar = next((b for b in tab.bars if b.index == number - 1), None)
    if bar is None or not bar.events:
        return f"Bar {number} is a rest: nothing is played."
    hand = round(tab.profile.max_span_mm)
    level = params.level_of(bar.section)
    hardest = max(bar.events, key=_effort)
    widest = max(bar.events, key=lambda e: e.shape.span_mm)
    played = [b for b in tab.bars if b.events]
    easier = sum(_bar_effort(b) < _bar_effort(bar) for b in played)
    lines = [
        f"Bar {number}, part {part_number(bar.section)}, level {level}, capo {tab.capo}.",
        f"Effort: more than {round(100 * easier / len(played))}% of the song's bars.",
        f"Notes: {sum(len(e.notes) for e in bar.events)}, at {len(bar.events)} moments.",
    ]
    if widest.shape.span_mm > 0:
        lines.append(
            f"Widest stretch: {_mm(widest.shape.span_mm)} mm of the player's {hand} mm hand span."
        )
    else:
        lines.append("Stretch: none, never two different frets at once.")
    s = hardest.shape
    where = f"the hand is at fret {s.position_fret}" if s.position_fret else "open strings only"
    lines.append(
        f"Hardest moment: beat {_beat(tab, bar, hardest):g}, {s.fingers} fingers, {where}."
    )
    barres = sorted({e.shape.barre for e in bar.events if e.shape.barre is not None})
    lines.append(f"Barre: fret {', '.join(map(str, barres))}." if barres else "Barre: none.")
    moves = [e for e in bar.events if e.cost.move > 0]
    lines.append(f"Hand moves up or down the neck: {len(moves)}.")
    phys, move = sum(e.cost.phys for e in bar.events), sum(e.cost.move for e in bar.events)
    lines.append(
        "Most of the effort is " + ("moving the hand." if move > phys else "holding the shapes.")
    )
    lines.append(
        "Why this shape: of the shapes this hand can reach at this level, the arranger takes the "
        "ones with the least stretch, fingers and hand movement over the whole phrase that still "
        "keep the melody and the chord."
    )
    return "\n".join(lines)


def _beat(tab: TabIR, bar: Bar, e: TabEvent) -> float:
    return 1 + (e.slot - bar.index * tab.time_sig[0] * tab.subdiv) / tab.subdiv


def part_number(section: str | None) -> str:
    return (section or "?").removeprefix("P")


# practice_plan ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Unit:
    """Parts with the same chords, practised together."""

    parts: list[str]  # section ids
    bars: list[int]
    hard_bars: list[int]
    difficulty: float

    @property
    def names(self) -> str:
        numbers = [part_number(p) for p in self.parts]
        return _ranges(map(int, numbers)) if all(map(str.isdigit, numbers)) else ", ".join(numbers)


def _section_tab(tab: TabIR, bars: Sequence[Bar]) -> TabIR:
    # fast_moves is only known for the whole song, so it is left out of every part alike
    summary = tab.summary.model_copy(update={"fast_moves": 0})
    return tab.model_copy(update={"bars": list(bars), "summary": summary})


def practice_units(ls: LeadSheet, tab: TabIR) -> list[Unit]:
    """Hardest first."""
    label = {s.id: s.label for s in ls.sections}
    groups: dict[str, dict[str, list[Bar]]] = {}
    for b in tab.bars:
        if b.events:
            section = b.section or ""
            groups.setdefault(label.get(section, ""), {}).setdefault(section, []).append(b)
    units = []
    for parts in groups.values():
        bars = [b for p in parts.values() for b in p]
        hard = sorted(bars, key=lambda b: (-_bar_effort(b), b.index))[:2]
        units.append(
            Unit(
                list(parts),
                [b.index + 1 for b in bars],
                sorted(b.index + 1 for b in hard),
                max(difficulty(_section_tab(tab, p)) for p in parts.values()),
            )
        )
    return sorted(units, key=lambda u: (-u.difficulty, u.bars[0]))


def practice_plan(args: dict[str, Any], ls: LeadSheet, tab: TabIR) -> str:
    notes: list[str] = []
    days = _clamp("days", _parse(PlanArgs, args).days, DAYS, notes)
    units = practice_units(ls, tab)
    if not units:
        raise ToolError("This tab has no notes to practise.")
    whole = max(1, days // 4) if days > 1 else 0  # last days: the song from start to end
    lines = [*notes, "Speeds are the player's speed menu, as a share of the song's tempo."]
    for (first, last), group in _share_days(days - whole, units):
        what = "; then ".join(
            f"part{'s' if len(u.parts) > 1 else ''} {u.names} (bars {_ranges(u.bars)}), "
            f"starting with bars {_ranges(u.hard_bars)}"
            for u in group
        )
        lines.append(f"{_days(first, last)}: {what}. Loop at 50%, up to 80% when it is clean.")
    if whole:
        lines.append(f"{_days(days - whole + 1, days)}: the whole song, from 80% up to 100%.")
    else:
        lines.append("End of the day: the whole song once at 60%.")
    return "\n".join(lines)


def _days(first: int, last: int) -> str:
    return f"Day {first}" if first == last else f"Days {first}-{last}"


def _share_days(days: int, units: list[Unit]) -> list[tuple[tuple[int, int], list[Unit]]]:
    """Split the days over the units: extra days go to the hardest, extra units share a day."""
    n = len(units)
    if days >= n:
        out, start = [], 1
        for i, u in enumerate(units):
            length = days // n + (i < days % n)
            out.append(((start, start + length - 1), [u]))
            start += length
        return out
    cuts = [round(i * n / days) for i in range(days + 1)]
    return [((d + 1, d + 1), units[cuts[d] : cuts[d + 1]]) for d in range(days)]


# what the model is told about the song ------------------------------------------------------------


def song_context(ls: LeadSheet, params: ChatParams, tab: TabIR) -> str:
    """Settings and parts, without a single note, title or file name."""
    capo = "none" if tab.capo == 0 else f"fret {tab.capo}"
    lines = [
        f"Whole song: level {params.level}, texture {params.texture}, capo {capo}, hand span "
        f"{params.span:g} mm, {len(tab.bars)} bars, {ls.tempo_bpm:.0f} bpm.",
        "Parts (id: bars, chord pattern, melody height):",
    ]
    bar = ls.meter.beats_per_bar * ls.grid.subdiv
    pitches = [n.midi for n in ls.melody.notes]
    for s in ls.sections:
        own = [n.midi for n in ls.melody.notes if s.start_slot <= n.slot < s.end_slot]
        height = f"{mean(own) - mean(pitches):+.0f} semitones" if own else "no melody"
        first, last = s.start_slot // bar + 1, max(s.start_slot, s.end_slot - 1) // bar + 1
        line = f"{s.id}: bars {first}-{last}, {s.label}, {height}"
        if o := params.parts.get(s.id):
            line += f", own level {o.level}" if o.level else ""
            line += f", own texture {o.texture}" if o.texture else ""
        lines.append(line)
    return "\n".join(lines)
