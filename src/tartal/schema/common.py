"""Shared constrained types and constants for every contract (01-interfaces, Conventions)."""

from __future__ import annotations

from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: Final = "1.0"  # lead sheet (its cache file name carries it: keep stable)
# Tab IR / arrange request: 1.1 (stage 5) adds texture names and summary.capo_costs/capo_auto.
# 1.2 (stage 6) adds the technique "grace:<fret>" and Indian-mode tabs (role "drone", techniques).
TAB_SCHEMA_VERSION: Final = "1.2"

# MIDI pitches of open strings 1..6 (1 = high E ... 6 = low E, alphaTex order).
STANDARD_TUNING: tuple[int, int, int, int, int, int] = (64, 59, 55, 50, 45, 40)

Midi = Annotated[int, Field(ge=0, le=127)]
PitchClass = Annotated[int, Field(ge=0, le=11, description="0 = C ... 11 = B")]
Cents = Annotated[float, Field(ge=-50.0, le=50.0)]
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
Seconds = Annotated[float, Field(ge=0.0)]
Slot = Annotated[int, Field(ge=0, description="16th-note slot from the first downbeat")]
StringNo = Annotated[int, Field(ge=1, le=6, description="1 = high E ... 6 = low E")]
Fret = Annotated[int, Field(ge=0, le=24, description="relative to the capo")]
Capo = Annotated[int, Field(ge=0, le=7)]
Level = Annotated[int, Field(ge=1, le=5)]
Millimetres = Annotated[float, Field(ge=0.0)]
Tuning = Annotated[list[Midi], Field(min_length=6, max_length=6)]


class Model(BaseModel):
    """Base for all contract models: unknown keys are errors, so typos fail loudly."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)
