"""Level presets from ``configs/levels.yaml`` (internal config, not a public contract)."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tartal.config import CONFIG_DIR, load_config
from tartal.schema.profile import TEXTURE_ALIASES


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
    off_register: float = Field(
        default=0.0, ge=0
    )  # arranger: per note and octave off the real pitch
    phrase_octave: float = Field(default=0.0, ge=0)  # arranger: octave change between phrases
    missing_bass: float = Field(ge=0)  # arranger: no bass note on a downbeat
    fill: float = Field(default=0.0, ge=0)  # arranger: a texture fill event left empty


class TextureSpec(_Cfg):
    """What a texture adds around the melody (``textures:`` in levels.yaml)."""

    bass: Literal["none", "open", "any"]  # open = open E/A/D only, and only if it is a chord tone
    alt_bass: bool = False  # root on even beats, fifth on odd beats, a bass event on every beat
    fills: int = Field(default=0, ge=0, le=2)  # chord tones on free 8ths between melody notes
    voicing_notes: int = Field(default=0, ge=0, le=6)  # chord voicings under the melody (0 = off)


class LevelConfig(_Cfg):
    max_fret: int = Field(ge=0, le=24)
    max_fingers: int = Field(ge=1, le=4)
    barre: Literal["none", "partial", "full"]
    texture: str
    min_note_s: float = Field(ge=0)  # shortest time between onsets (s); closer notes merge
    ornaments: Literal["none", "slides", "all"]  # Indian ornaments kept from the lead sheet
    bass_beats: list[int] | Literal["all"]  # beat positions (0 = downbeat) allowing a bass note
    melody_strings: list[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5, 6])
    # span limit in frets (highest - lowest fretted) instead of mm; only the frets-not-mm baseline
    max_fret_span: int | None = Field(default=None, ge=1)
    w: Weights

    def bass_allowed(self, beat_pos: int | None) -> bool:
        """True if a bass note may start at this beat position (None = between beats)."""
        if beat_pos is None:
            return False
        return self.bass_beats == "all" or beat_pos in self.bass_beats


def load_levels(config_dir: Path = CONFIG_DIR) -> dict[int, LevelConfig]:
    """All levels from ``levels.yaml``, keyed 1..5 (each texture must be defined there)."""
    raw = load_config("levels", config_dir)
    levels = {int(k): LevelConfig.model_validate(v) for k, v in raw["levels"].items()}
    if sorted(levels) != [1, 2, 3, 4, 5]:
        raise ValueError(f"levels.yaml must define levels 1..5, got {sorted(levels)}")
    textures = set(raw.get("textures", {}))
    for k, cfg in levels.items():
        if cfg.texture not in textures:
            raise ValueError(f"level {k}: unknown texture {cfg.texture!r}")
        if not cfg.melody_strings or not set(cfg.melody_strings) <= {1, 2, 3, 4, 5, 6}:
            raise ValueError(f"level {k}: melody_strings must be strings 1..6")
    return levels


def load_textures(config_dir: Path = CONFIG_DIR) -> dict[str, TextureSpec]:
    """Texture definitions from ``levels.yaml``."""
    raw = load_config("levels", config_dir).get("textures", {})
    return {name: TextureSpec.model_validate(v) for name, v in raw.items()}


@cache
def texture_spec(name: str) -> TextureSpec:
    """One texture from the default ``configs/levels.yaml`` (cached; schema-1.0 names accepted)."""
    name = TEXTURE_ALIASES.get(name, name)
    textures = load_textures()
    if name not in textures:
        raise ValueError(f"unknown texture {name!r}; known: {sorted(textures)}")
    return textures[name]


@cache
def level_config(level: int) -> LevelConfig:
    """Preset for one level from the default ``configs/levels.yaml`` (cached)."""
    return load_levels()[level]
