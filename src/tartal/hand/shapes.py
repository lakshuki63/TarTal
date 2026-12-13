"""Chord-shape library and voicing generation.

Shapes live in ``configs/shapes/*.yaml`` as ``{name, quality, root_string, frets, movable}`` with
frets for strings 1..6 relative to the capo (``x`` = muted). Movable shapes are written in open form
(shift 0) and placed at every shift; their open strings become the barre.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from tartal.config import CONFIG_DIR
from tartal.schema import HandProfile

from .fingering import Fingering, Note, finger, notes_from_frets
from .geometry import event_span_mm
from .levels import LevelConfig
from .rules import check

SHAPES_DIR = CONFIG_DIR / "shapes"

# Intervals (semitones above the root) for each shape quality.
QUALITY_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "7": (0, 4, 7, 10),
    "min7": (0, 3, 7, 10),
    "maj7": (0, 4, 7, 11),
    "5": (0, 7),
}

# Huge span: used when no hand profile is given, so only the level rules apply.
_NO_SPAN_LIMIT_MM = 1e6


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    quality: str
    root_string: int = Field(ge=1, le=6)
    frets: tuple[int | None, ...]
    movable: bool

    @field_validator("frets", mode="before")
    @classmethod
    def _muted(cls, v: Any) -> Any:
        if isinstance(v, list | tuple):
            return tuple(None if f in ("x", "X", None) else f for f in v)
        return v

    @model_validator(mode="after")
    def _check(self) -> Shape:
        if len(self.frets) != 6:
            raise ValueError(f"{self.name}: need 6 frets, got {len(self.frets)}")
        if self.frets[self.root_string - 1] is None:
            raise ValueError(f"{self.name}: root string {self.root_string} is muted")
        if self.quality not in QUALITY_INTERVALS:
            raise ValueError(f"{self.name}: unknown quality {self.quality!r}")
        return self

    @property
    def root_fret(self) -> int:
        fret = self.frets[self.root_string - 1]
        assert fret is not None  # checked in the validator
        return fret


@dataclass(frozen=True)
class PlacedShape:
    shape: Shape
    shift: int
    frets: tuple[int | None, ...]


@dataclass(frozen=True)
class Voicing:
    name: str  # shape name plus shift, e.g. "E_shape_min@2"
    notes: tuple[Note, ...]  # (string, fret_rel), sorted by string
    melody: Note | None
    fingering: Fingering
    span_mm: float
    root_pc: int


def load_shapes(dir: Path = SHAPES_DIR) -> list[Shape]:
    """All shapes from ``dir/*.yaml`` (files in name order)."""
    shapes: list[Shape] = []
    for path in sorted(Path(dir).glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        shapes.extend(Shape.model_validate(entry) for entry in data.get("shapes", []))
    return shapes


@cache
def _default_shapes() -> tuple[Shape, ...]:
    return tuple(load_shapes())


def expand_shapes(shapes: Iterable[Shape], max_fret: int) -> list[PlacedShape]:
    """Fixed shapes as they are; movable shapes at shifts 0..max_fret (frets kept <= 24)."""
    placed: list[PlacedShape] = []
    for shape in shapes:
        for shift in range(max_fret + 1 if shape.movable else 1):
            frets = tuple(None if f is None else f + shift for f in shape.frets)
            if all(f is None or f <= 24 for f in frets):
                placed.append(PlacedShape(shape, shift, frets))
    return placed


@cache
def _placed_default(
    tuning: tuple[int, ...], capo: int
) -> tuple[tuple[str, tuple[Note, ...], frozenset[int]], ...]:
    """Default shape library placed at every shift: (name, notes, pitch classes), cached."""
    out = []
    for placed in expand_shapes(_default_shapes(), 24):
        notes = notes_from_frets(placed.frets)
        pcs = frozenset((tuning[s - 1] + capo + f) % 12 for s, f in notes)
        out.append((f"{placed.shape.name}@{placed.shift}", notes, pcs))
    return tuple(out)


def _placed(
    shapes: Sequence[Shape] | None, tuning: Sequence[int], capo: int
) -> Iterable[tuple[str, tuple[Note, ...], frozenset[int]]]:
    if shapes is None:
        return _placed_default(tuple(tuning), capo)
    return [
        (
            f"{p.shape.name}@{p.shift}",
            (notes := notes_from_frets(p.frets)),
            frozenset((tuning[s - 1] + capo + f) % 12 for s, f in notes),
        )
        for p in expand_shapes(shapes, 24)
    ]


def voicings(
    chord_pcs: Sequence[int],
    root_pc: int,
    melody_midi: int | None,
    tuning: Sequence[int],
    capo: int,
    level_cfg: LevelConfig,
    *,
    profile: HandProfile | None = None,
    shapes: Sequence[Shape] | None = None,
) -> list[Voicing]:
    """Playable shapes for a chord, optionally with the melody note on top.

    A shape fits if its pitch classes are chord tones and it has every chord tone except an
    optional fifth (the root is required). With a melody, shape notes at or above the melody are
    dropped and the melody is placed on any string (replacing that string's note); the melody may
    be a non-chord tone. Every voicing passes ``rules.check`` for the level (and the hand span when
    ``profile`` is given).
    """
    chord = set(chord_pcs)
    if root_pc not in chord:
        raise ValueError(f"root {root_pc} not in chord {sorted(chord)}")
    fifth = (root_pc + 7) % 12
    required = chord - {fifth} if fifth in chord else chord
    prof = (profile or HandProfile(max_span_mm=_NO_SPAN_LIMIT_MM)).model_copy(
        update={"tuning": list(tuning)}
    )

    def pitch(note: Note) -> int:
        return tuning[note[0] - 1] + capo + note[1]

    def make(name: str, notes: Sequence[Note], melody: Note | None) -> Voicing | None:
        notes = tuple(sorted(notes))
        if check(notes, capo, prof, level_cfg, melody=melody):
            return None
        return Voicing(
            name=name,
            notes=notes,
            melody=melody,
            fingering=finger(notes, capo),
            span_mm=event_span_mm(notes, capo, prof.scale_length_mm),
            root_pc=root_pc,
        )

    out: dict[tuple[Note, ...], Voicing] = {}
    for name, notes, pcs in _placed(shapes, tuning, capo):
        if not pcs <= chord:
            continue
        candidates: list[tuple[list[Note], Note | None]] = []
        if melody_midi is None:
            if required <= pcs:
                candidates.append((list(notes), None))
        else:
            base = [n for n in notes if pitch(n) < melody_midi]
            for string in range(1, 7):
                fret = melody_midi - tuning[string - 1] - capo
                if not 0 <= fret <= 24:
                    continue
                mel = (string, fret)
                final = [n for n in base if n[0] != string] + [mel]
                fpcs = {pitch(n) % 12 for n in final}
                if len(final) >= 2 and required <= fpcs and fpcs - {melody_midi % 12} <= chord:
                    candidates.append((final, mel))
        for cand_notes, cand_melody in candidates:
            v = make(name, cand_notes, cand_melody)
            if v is not None and v.notes not in out:
                out[v.notes] = v
    return sorted(out.values(), key=lambda v: (v.fingering.position or 0, v.notes))
