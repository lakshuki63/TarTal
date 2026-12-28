"""Hand profile (01-interfaces §2) and arrange request (§3)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from .common import STANDARD_TUNING, Capo, Level, Model, Tuning

# Placeholder spans (mm) used for evaluation, per 01-interfaces §2.
EVAL_SPANS_MM: dict[str, float] = {"small": 80.0, "average": 100.0, "large": 120.0}


class Fitts(Model):
    """Fitts-law move-time coefficients: MT = a + b * log2(1 + D / W)."""

    a: float = 0.10
    b: float = 0.12


class HandProfile(Model):
    max_span_mm: float = Field(default=100.0, gt=0)
    scale_length_mm: float = Field(default=648.0, gt=0)
    level: Level = 1
    tuning: Tuning = Field(default_factory=lambda: list(STANDARD_TUNING))
    left_handed: bool = False
    fitts: Fitts = Field(default_factory=Fitts)


Texture = Literal[
    "auto",
    "melody",
    "melody_open_bass",
    "melody_bass_13",
    "arpeggio",
    "fingerstyle_alt_bass",
    "fingerstyle_full",
]
# Schema 1.0 names, still accepted on input.
TEXTURE_ALIASES: dict[str, str] = {
    "melody_bass": "melody_bass_13",
    "fingerstyle": "fingerstyle_full",
}
Tala = Literal["dadra", "rupak", "keherwa", "teentaal"]


def _texture_name(v: object) -> object:
    return TEXTURE_ALIASES.get(v, v) if isinstance(v, str) else v


class SectionOverride(Model):
    """Settings of one section where they differ from the rest of the song (null = the same)."""

    level: Level | None = None
    texture: Texture | None = None

    _old_names = field_validator("texture", mode="before")(_texture_name)


class ArrangeOptions(Model):
    capo: Literal["auto"] | Capo = "auto"
    texture: Texture = "auto"
    sections: list[str] | None = None  # arrange only these, leave the other bars empty
    overrides: dict[str, SectionOverride] = Field(default_factory=dict)  # by section id
    indian_mode: Literal["auto", "on", "off"] = "auto"
    tala: Tala | None = None
    use_lm: bool = True
    k_best: int = Field(default=20, ge=1)
    seed: int = 0

    _old_names = field_validator("texture", mode="before")(_texture_name)


class ArrangeRequest(Model):
    leadsheet_sha: str = Field(min_length=1)
    profile: HandProfile
    level: Level
    options: ArrangeOptions = Field(default_factory=ArrangeOptions)
