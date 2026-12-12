"""Lead sheet contract (01-interfaces §1).

Written by listen/, enriched by indian/, read by arrange/.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .common import (
    SCHEMA_VERSION,
    Cents,
    Confidence,
    Midi,
    Model,
    PitchClass,
    Seconds,
    Slot,
)

# Tolerance (s) for "monophonic": a note may end this much after the next one starts.
_MONO_TOL_S = 1e-3


class AudioInfo(Model):
    sha256: str = Field(min_length=1)
    duration_s: Seconds
    sr: int = Field(gt=0)
    trimmed_to_s: Seconds | None = None


class Provenance(Model):
    created_at: datetime
    models: dict[str, str] = Field(default_factory=dict)


class Meter(Model):
    beats_per_bar: int = Field(ge=1)
    tala: str | None = None
    sam_beat: int = Field(default=0, ge=0)


class Beat(Model):
    i: int = Field(ge=0)
    t: Seconds
    bar: int = Field(ge=0)
    pos: int = Field(ge=0)
    downbeat: bool


class Grid(Model):
    subdiv: int = Field(default=4, ge=1)
    n_slots: int = Field(ge=0)


class Tonic(Model):
    pc: PitchClass
    hz: float = Field(gt=0)
    confidence: Confidence
    method: str


class Key(Model):
    mode: Literal["major", "minor", "raga", "unknown"]
    allowed_pcs: list[PitchClass]
    confidence: Confidence


class SlideOrnament(Model):
    type: Literal["slide"] = "slide"
    to_midi: Midi
    dur_slots: int = Field(ge=1)


class VibratoOrnament(Model):
    type: Literal["vibrato"] = "vibrato"
    depth_cents: float = Field(ge=0)
    rate_hz: float = Field(gt=0)


class BendOrnament(Model):
    """Andolan / shruti; arranged at level 5 only."""

    type: Literal["bend"] = "bend"
    cents: float


class GraceOrnament(Model):
    type: Literal["grace"] = "grace"
    from_midi: Midi


Ornament = Annotated[
    SlideOrnament | VibratoOrnament | BendOrnament | GraceOrnament,
    Field(discriminator="type"),
]


class MelodyNote(Model):
    id: int = Field(ge=0)
    onset: Seconds
    offset: Seconds
    slot: Slot
    dur_slots: int = Field(ge=1)
    midi: Midi
    cents: Cents = 0.0
    conf: Confidence
    ornament: Ornament | None = None

    @model_validator(mode="after")
    def _offset_after_onset(self) -> MelodyNote:
        if self.offset <= self.onset:
            raise ValueError(f"note {self.id}: offset {self.offset} <= onset {self.onset}")
        return self


class Melody(Model):
    source_by_section: dict[str, str] = Field(default_factory=dict)
    notes: list[MelodyNote] = Field(default_factory=list)

    @model_validator(mode="after")
    def _sorted_and_monophonic(self) -> Melody:
        for prev, cur in zip(self.notes, self.notes[1:], strict=False):
            if cur.onset < prev.onset:
                raise ValueError(f"melody notes not sorted by onset at id {cur.id}")
            if prev.offset > cur.onset + _MONO_TOL_S:
                raise ValueError(f"melody not monophonic: note {prev.id} overlaps {cur.id}")
        return self


class ChordSpan(Model):
    start: Seconds
    end: Seconds
    slot: Slot
    dur_slots: int = Field(ge=1)
    label: str = Field(description="Harte-style, e.g. 'D:maj', 'A:min7', 'N' for no chord")
    root_pc: PitchClass | None = None
    quality: str
    bass_pc: PitchClass | None = None
    pcs: list[PitchClass] = Field(default_factory=list)
    confidence: Confidence


class BassNote(Model):
    onset: Seconds
    offset: Seconds
    slot: Slot
    midi: Midi
    conf: Confidence


class Section(Model):
    id: str
    label: str
    start_slot: Slot
    end_slot: Slot


class DroneRegion(Model):
    start_slot: Slot
    end_slot: Slot
    reason: str


class LeadSheet(Model):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    audio: AudioInfo
    provenance: Provenance
    meter: Meter
    tempo_bpm: float = Field(gt=0)
    beats: list[Beat] = Field(default_factory=list)
    grid: Grid
    tonic: Tonic | None = None
    key: Key | None = None
    melody: Melody = Field(default_factory=Melody)
    chords: list[ChordSpan] = Field(default_factory=list)
    bass: list[BassNote] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    drone: list[DroneRegion] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
