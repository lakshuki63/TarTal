"""Level presets from ``configs/levels.yaml`` (internal config, not a public contract)."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tartal.config import CONFIG_DIR, load_config


class _Cfg(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Weights(_Cfg):
    phys: float
    stretch: float
    fingers: float
    barre: float
    pos: float
    open: float
    move: float
    melody: float
    chord: float
    bass: float
    lm: float
    melody_octave: float = Field(ge=0)  # arranger: melody moved by an octave
    missing_bass: float = Field(ge=0)  # arranger: no bass note on a downbeat


class LevelConfig(_Cfg):
    max_fret: int = Field(ge=0, le=24)
    max_fingers: int = Field(ge=1, le=4)
    barre: Literal["none", "partial", "full"]
    texture: str
    subdiv_min: int = Field(ge=1)
    ornaments: bool
    bass_beats: list[int] | Literal["all"]  # beat positions (0 = downbeat) allowing a bass note
    w: Weights

    def bass_allowed(self, beat_pos: int | None) -> bool:
        """True if a bass note may start at this beat position (None = between beats)."""
        if beat_pos is None:
            return False
        return self.bass_beats == "all" or beat_pos in self.bass_beats


def load_levels(config_dir: Path = CONFIG_DIR) -> dict[int, LevelConfig]:
    """All levels from ``levels.yaml``, keyed 1..5."""
    raw = load_config("levels", config_dir)["levels"]
    levels = {int(k): LevelConfig.model_validate(v) for k, v in raw.items()}
    if sorted(levels) != [1, 2, 3, 4, 5]:
        raise ValueError(f"levels.yaml must define levels 1..5, got {sorted(levels)}")
    return levels


@cache
def level_config(level: int) -> LevelConfig:
    """Preset for one level from the default ``configs/levels.yaml`` (cached)."""
    return load_levels()[level]
