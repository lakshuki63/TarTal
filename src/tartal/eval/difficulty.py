"""Difficulty score of a tab: weighted mean of normalised components (``configs/difficulty.yaml``).

Works on the Tab IR alone (no lead sheet), so baselines and other systems can be scored the same
way. Components (each roughly 0..1, see the YAML): max span / player span, mean fingers / 4,
barres per bar, fast moves per second, mean relative position / 12, notes per second / 8.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from tartal.config import CONFIG_DIR, load_config
from tartal.schema import TabIR


class DifficultyWeights(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    span: float = Field(ge=0)
    fingers: float = Field(ge=0)
    barres: float = Field(ge=0)
    fast: float = Field(ge=0)
    position: float = Field(ge=0)
    density: float = Field(ge=0)


def load_weights(config_dir: Path = CONFIG_DIR) -> DifficultyWeights:
    return DifficultyWeights.model_validate(load_config("difficulty", config_dir)["weights"])


@cache
def _default_weights() -> DifficultyWeights:
    return load_weights()


def components(tab: TabIR) -> dict[str, float]:
    """The unweighted, normalised components (0 for an empty tab)."""
    events = [e for b in tab.bars for e in b.events if e.notes]
    keys = ("span", "fingers", "barres", "fast", "position", "density")
    if not events:
        return dict.fromkeys(keys, 0.0)
    first = min(e.slot for e in events)
    last = max(e.slot + e.dur_slots for e in events)
    seconds = max((last - first) / tab.subdiv * 60.0 / tab.tempo_bpm, 1e-3)
    n_bars = len({b.index for b in tab.bars if any(e.notes for e in b.events)})
    return {
        "span": max(e.shape.span_mm for e in events) / tab.profile.max_span_mm,
        "fingers": sum(e.shape.fingers for e in events) / len(events) / 4,
        "barres": sum(e.shape.barre is not None for e in events) / n_bars,
        "fast": tab.summary.fast_moves / seconds,
        "position": sum(e.shape.position_fret for e in events) / len(events) / 12,
        "density": sum(len(e.notes) for e in events) / seconds / 8,
    }


def difficulty(tab: TabIR, weights: DifficultyWeights | None = None) -> float:
    """Weighted mean of ``components(tab)``."""
    w = (weights or _default_weights()).model_dump()
    total = sum(w.values())
    if total == 0:
        return 0.0
    comps = components(tab)
    return sum(w[k] * comps[k] for k in w) / total
