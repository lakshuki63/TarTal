"""``tartal eval``: the six metrics for a folder of tabs -> CSV rows.

Tabs are files ``<song>.level<N>.tab.json`` (as written by ``scripts/levels_report.py``); other
files (``<song>.melody.tab.json``, alphaTex, HTML) are skipped. Each tab finds its lead sheet
through ``tab.leadsheet_sha`` in the lead-sheet cache (``<cache>/<sha>/leadsheet@1.0.json``).

Output: one row per (song, system, level, profile_span) with every metric, and one monotonicity
row per (song, system). Parquet is not written (``pyarrow`` is not a dependency; see DECISIONS).
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from tartal.schema import LeadSheet, TabIR

from . import metrics
from .difficulty import difficulty

TAB_RE = re.compile(r"^(?P<song>.+)\.level(?P<level>[1-5])\.tab\.json$")
LEADSHEET_FILE = f"leadsheet@{LeadSheet.model_fields['schema_version'].default}.json"

COLUMNS = [
    "song", "system", "level", "profile_span", "scale_mm", "capo", "n_events",
    "raw_pitch", "raw_chroma", "note_pitch", "note_chroma", "chord_coverage",
    "reach_80", "reach_100", "reach_120",
    "max_span_mm", "moves", "fast_moves",
    "difficulty", "difficulty_summary",
    "sa_err_cents", "glides", "glide_slide_rate",
]  # fmt: skip
MONO_COLUMNS = ["song", "system", "levels", "difficulties", "monotonicity"]


@dataclass(frozen=True)
class TabFile:
    song: str
    level: int
    path: Path


def find_tabs(
    directory: Path, songs: Sequence[str] | None = None, levels: Sequence[int] | None = None
) -> list[TabFile]:
    out = []
    for p in sorted(directory.iterdir()):
        m = TAB_RE.match(p.name)
        if m is None:
            continue
        song, level = m["song"], int(m["level"])
        if songs and song not in songs:
            continue
        if levels and level not in levels:
            continue
        out.append(TabFile(song, level, p))
    return out


def load_sa_csv(path: Path | None) -> dict[str, float]:
    """``song,sa_hz`` rows (e.g. Sa by ear) -> {song: Hz}; blank cells are skipped."""
    if path is None:
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {r["song"]: float(r["sa_hz"]) for r in csv.DictReader(f) if r.get("sa_hz")}


def evaluate(
    tab: TabIR, ls: LeadSheet, *, song: str, system: str, sa_hz: float | None = None
) -> dict[str, object]:
    """One CSV row: every metric for one tab."""
    mel = metrics.melody_accuracy(tab, ls)
    reach = metrics.reach_rate(tab)
    sm = metrics.stretch_and_moves(tab)
    ind = metrics.indian_checks(tab, ls, sa_hz)
    return {
        "song": song,
        "system": system,
        "level": tab.level,
        "profile_span": tab.profile.max_span_mm,
        "scale_mm": tab.profile.scale_length_mm,
        "capo": tab.capo,
        "n_events": sum(len(b.events) for b in tab.bars),
        "raw_pitch": mel["raw_pitch"],
        "raw_chroma": mel["raw_chroma"],
        **metrics.melody_note_accuracy(tab, ls),
        "chord_coverage": metrics.chord_coverage(tab, ls),
        **{f"reach_{int(s)}": v for s, v in reach.items()},
        **sm,
        "difficulty": metrics.difficulty_from_notes(tab),
        "difficulty_summary": round(difficulty(tab), 4),
        **ind,
    }


def evaluate_dir(
    directory: Path,
    cache_root: Path,
    *,
    system: str = "tartal",
    songs: Sequence[str] | None = None,
    levels: Sequence[int] | None = None,
    sa_by_song: dict[str, float] | None = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """(metric rows, monotonicity rows) for the tabs in ``directory``."""
    sa_by_song = sa_by_song or {}
    rows: list[dict[str, object]] = []
    by_song: dict[str, dict[int, TabIR]] = {}
    sheets: dict[str, LeadSheet] = {}
    for tf in find_tabs(directory, songs, levels):
        tab = TabIR.model_validate_json(tf.path.read_text(encoding="utf-8"))
        if tab.leadsheet_sha not in sheets:
            ls_path = cache_root / tab.leadsheet_sha / LEADSHEET_FILE
            if not ls_path.exists():
                raise FileNotFoundError(f"{tf.path.name}: lead sheet not found at {ls_path}")
            sheets[tab.leadsheet_sha] = LeadSheet.model_validate_json(
                ls_path.read_text(encoding="utf-8")
            )
        ls = sheets[tab.leadsheet_sha]
        rows.append(evaluate(tab, ls, song=tf.song, system=system, sa_hz=sa_by_song.get(tf.song)))
        by_song.setdefault(tf.song, {})[tf.level] = tab
    mono = []
    for song, tabs in by_song.items():
        lv = sorted(tabs)
        mono.append(
            {
                "song": song,
                "system": system,
                "levels": " ".join(map(str, lv)),
                "difficulties": " ".join(
                    f"{metrics.difficulty_from_notes(tabs[x]):.4f}" for x in lv
                ),
                "monotonicity": metrics.monotonicity(tabs),
            }
        )
    return rows, mono


def _cell(v: object) -> object:
    return "nan" if isinstance(v, float) and math.isnan(v) else v


def write_csv(path: Path, rows: Iterable[dict[str, object]], columns: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(columns), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(v) for k, v in r.items()})
