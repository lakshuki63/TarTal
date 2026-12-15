"""Tab IR contract (01-interfaces §4): written by arrange/, read by render/, eval/, api/, web."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, PositiveFloat, field_validator, model_validator

from .common import (
    TAB_SCHEMA_VERSION,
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

# grace:<fret> (tab 1.2, stage 6): a grace note on the same string just before this note.
_TECHNIQUE_RE = re.compile(
    r"^(slide_to|slide_from|vibrato|hammer|pull|let_ring|bend:-?\d+|grace:\d+)$"
)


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
    # schema 1.1: this bar's real tempo (mean over the bar) and each beat's real tempo, from the
    # song's beat grid (the tempo map); null = TabIR.tempo_bpm
    tempo_bpm: float | None = Field(default=None, gt=0)
    beat_tempos: list[PositiveFloat] | None = None
    events: list[TabEvent] = Field(default_factory=list)


class TabSummary(Model):
    total_cost: float
    max_span_mm: Millimetres
    fast_moves: int = Field(ge=0)
    melody_coverage: float = Field(ge=0.0, le=1.0)
    chord_coverage: float = Field(ge=0.0, le=1.0)
    difficulty: float
    # schema 1.1: total cost per capo tried by the capo search (null when the capo was fixed)
    capo_costs: dict[Capo, float] | None = None
    capo_auto: bool = False


class TabIR(Model):
    schema_version: Literal["1.0", "1.1", "1.2"] = TAB_SCHEMA_VERSION
    leadsheet_sha: str = Field(min_length=1)
    profile: HandProfile
    level: Level
    capo: Capo = 0
    tuning: Tuning
    tempo_bpm: float = Field(gt=0)
    # schema 1.1: audio time (s) of slot 0, the first downbeat; with the bar tempos it maps any
    # slot back to the song's timeline
    start_s: float | None = Field(default=None, ge=0)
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
