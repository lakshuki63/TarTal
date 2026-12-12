"""Tab IR contract (01-interfaces §4): written by arrange/, read by render/, eval/, api/, web."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .common import (
    SCHEMA_VERSION,
    Capo,
    Fret,
    Level,
    Midi,
    Millimetres,
    Model,
    Slot,
    StringNo,
    Tuning,
)
from .profile import HandProfile

NoteRole = Literal["melody", "bass", "harmony", "drone"]

_TECHNIQUE_RE = re.compile(r"^(slide_to|slide_from|vibrato|hammer|pull|let_ring|bend:-?\d+)$")


class TabNote(Model):
    string: StringNo
    fret: Fret
    role: NoteRole
    midi: Midi
    technique: str | None = None

    @field_validator("technique")
    @classmethod
    def _known_technique(cls, v: str | None) -> str | None:
        if v is not None and not _TECHNIQUE_RE.match(v):
            raise ValueError(f"unknown technique {v!r}")
        return v


class Shape(Model):
    id: str
    barre: Fret | None = Field(default=None, description="barre fret (relative to capo) or null")
    fingers: int = Field(ge=0, le=4)
    span_mm: Millimetres
    position_fret: Fret


class EventCost(Model):
    phys: float
    music: float
    move: float
    lm: float | None = None


class TabEvent(Model):
    slot: Slot = Field(
        description="absolute slot from the first downbeat (same grid as the lead sheet)"
    )
    dur_slots: int = Field(ge=1)
    notes: list[TabNote] = Field(min_length=1)
    shape: Shape
    cost: EventCost

    @model_validator(mode="after")
    def _one_note_per_string(self) -> TabEvent:
        strings = [n.string for n in self.notes]
        if len(strings) != len(set(strings)):
            raise ValueError(f"event at slot {self.slot}: two notes on one string {strings}")
        return self


class Bar(Model):
    index: int = Field(ge=0)
    section: str | None = None
    events: list[TabEvent] = Field(default_factory=list)


class TabSummary(Model):
    total_cost: float
    max_span_mm: Millimetres
    fast_moves: int = Field(ge=0)
    melody_coverage: float = Field(ge=0.0, le=1.0)
    chord_coverage: float = Field(ge=0.0, le=1.0)
    difficulty: float


class TabIR(Model):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    leadsheet_sha: str = Field(min_length=1)
    profile: HandProfile
    level: Level
    capo: Capo = 0
    tuning: Tuning
    tempo_bpm: float = Field(gt=0)
    time_sig: tuple[int, int] = (4, 4)
    subdiv: int = Field(default=4, ge=1)
    bars: list[Bar] = Field(default_factory=list)
    summary: TabSummary
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _midi_matches_fretboard(self) -> TabIR:
        """midi must equal tuning[string-1] + capo + fret (frets are relative to the capo)."""
        for bar in self.bars:
            for ev in bar.events:
                for n in ev.notes:
                    expected = self.tuning[n.string - 1] + self.capo + n.fret
                    if n.midi != expected:
                        raise ValueError(
                            f"bar {bar.index} slot {ev.slot}: string {n.string} fret {n.fret} "
                            f"capo {self.capo} gives midi {expected}, not {n.midi}"
                        )
        return self
