"""Thresholds of the Indian-music features from ``configs/indian.yaml`` (internal config)."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from tartal.config import CONFIG_DIR, load_config


class _Cfg(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TonicWeights(_Cfg):
    pa: float = Field(ge=0)
    drone: float = Field(ge=0)
    bass: float = Field(ge=0)


class TonicCfg(_Cfg):
    bin_cents: int = Field(gt=0)
    smooth_cents: float = Field(ge=0)
    candidates: int = Field(ge=1)
    min_peak_sep_cents: float = Field(ge=0)
    weights: TonicWeights
    hz_range: tuple[float, float]


class RagaCfg(_Cfg):
    min_share: float = Field(ge=0, le=1)


class DroneCfg(_Cfg):
    conf_thresh: float = Field(ge=0, le=1)
    window_bars: int = Field(ge=1)
    n_share: float = Field(ge=0, le=1)
    auto_ratio: float = Field(ge=0, le=1)
    tone_level: float = Field(ge=0, le=1)
    tone_share: float = Field(ge=0, le=1)


class GamakCfg(_Cfg):
    voicing_threshold: float = Field(ge=0)
    median_ms: float = Field(ge=0)
    steady_slope: float = Field(gt=0)
    steady_min_ms: float = Field(gt=0)
    steady_max_std: float = Field(gt=0)
    glide_min_cents: float = Field(gt=0)
    glide_ms: tuple[float, float]
    glide_max_wiggle: float = Field(ge=1)
    vib_hz: tuple[float, float]
    vib_cents: tuple[float, float]
    vib_min_crossings: int = Field(ge=1)
    bend_off_cents: float = Field(ge=0, le=50)
    grace_max_ms: float = Field(gt=0)
    min_note_ms: float = Field(gt=0)


class SaCapoCfg(_Cfg):
    bonus: float = Field(ge=0, lt=1)


class TalaCfg(_Cfg):
    beats: int = Field(ge=2)
    vibhag: list[int]


class IndianConfig(_Cfg):
    tonic: TonicCfg
    raga: RagaCfg
    drone: DroneCfg
    gamak: GamakCfg
    sa_capo: SaCapoCfg
    talas: dict[str, TalaCfg]


def load_indian(config_dir: Path = CONFIG_DIR) -> IndianConfig:
    cfg = IndianConfig.model_validate(load_config("indian", config_dir))
    for name, t in cfg.talas.items():
        if sum(t.vibhag) != t.beats:
            raise ValueError(f"tala {name}: vibhag {t.vibhag} does not add up to {t.beats}")
    return cfg


@cache
def indian_config() -> IndianConfig:
    """The default ``configs/indian.yaml`` (cached)."""
    return load_indian()
