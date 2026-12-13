"""Stage 5 report: levels 1-5 x cached songs with capo search, for monotonicity and the playtest.

Writes (songs by manifest id only):
- ``results/05-levels-capo/monotonicity.csv``: difficulty and its components per song and level
- ``results/05-levels-capo/capo_costs.csv``: total cost per capo 0-7 per song and level
- ``results/05-levels-capo/timing.csv``: does the tab play at the song's timestamps, with its pauses
  (``eval.timing.timing_report``), per song and level, plus the raw melody (``melody`` row)
- ``data/results/05-levels-capo/``: tab JSON + alphaTex + viewer HTML per song and level, and
  ``<id>.melody.*``: the lead-sheet melody alone (level 5, capo 0) to tell a Listen error (melody
  page wrong) from an arranger error (only a level page wrong). Gitignored: tabs stay local.

    uv run python scripts/levels_report.py [--span 100] [--scale 648]
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from dataclasses import asdict
from pathlib import Path

from tartal.arrange.arranger import arrange
from tartal.eval.difficulty import components
from tartal.eval.timing import timing_report
from tartal.render.alphatex import render_alphatex
from tartal.render.html import viewer_page
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arrange_timings import cached_leadsheets

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "05-levels-capo"
OUT_DATA = ROOT / "data" / "results" / "05-levels-capo"
LEVELS = (1, 2, 3, 4, 5)
COMPONENTS = ("span", "fingers", "barres", "fast", "position", "density")


def monotone(prev: float | None, cur: float) -> str:
    """'<' harder than the level below; 'tie' within 0.001 (allowed when the level adds nothing)."""
    if prev is None:
        return ""
    if prev < cur:
        return "<"
    return "tie" if prev - cur <= 1e-3 else "NOT <"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=float, default=100.0, help="max hand span (mm)")
    ap.add_argument("--scale", type=float, default=648.0, help="scale length (mm)")
    args = ap.parse_args()
    profile = HandProfile(max_span_mm=args.span, scale_length_mm=args.scale)
    OUT.mkdir(parents=True, exist_ok=True)
    OUT_DATA.mkdir(parents=True, exist_ok=True)

    mono_rows: list[dict[str, object]] = []
    capo_rows: list[dict[str, object]] = []
    timing_rows: list[dict[str, object]] = []

    def write_pages(name: str, title: str, tab: TabIR) -> None:
        text = render_alphatex(tab, title=title)
        (OUT_DATA / f"{name}.tab.json").write_text(tab.model_dump_json(indent=1), "utf-8")
        (OUT_DATA / f"{name}.alphatex").write_text(text, "utf-8")
        (OUT_DATA / f"{name}.html").write_text(viewer_page(text, name), "utf-8")

    def timing_row(sid: str, level: str, tab: TabIR, ls: LeadSheet) -> dict[str, object]:
        r = timing_report(tab, ls)
        return {"song": sid, "level": level, "capo": tab.capo, **asdict(r)}

    for sid, ls in cached_leadsheets():
        raw = arrange(ls, profile, 5, ArrangeOptions(capo=0, texture="melody"))
        write_pages(f"{sid}.melody", f"{sid} melody only", raw)
        timing_rows.append(timing_row(sid, "melody", raw, ls))
        prev = None
        for level in LEVELS:
            t = time.perf_counter()
            tab = arrange(ls, profile, level, ArrangeOptions())
            elapsed = time.perf_counter() - t
            s = tab.summary
            comps = components(tab)
            n_events = sum(len(b.events) for b in tab.bars)
            mono_rows.append(
                {
                    "song": sid,
                    "level": level,
                    "capo": tab.capo,
                    "difficulty": round(s.difficulty, 4),
                    "monotone": monotone(prev, s.difficulty),
                    **{k: round(comps[k], 4) for k in COMPONENTS},
                    "events": n_events,
                    "melody_coverage": s.melody_coverage,
                    "chord_coverage": s.chord_coverage,
                    "max_span_mm": s.max_span_mm,
                    "fast_moves": s.fast_moves,
                    "search_s": round(elapsed, 2),
                }
            )
            prev = s.difficulty
            costs = s.capo_costs or {}
            capo_rows.append(
                {"song": sid, "level": level, "best": tab.capo}
                | {f"capo{c}": costs.get(c) for c in range(8)}
            )
            write_pages(f"{sid}.level{level}", f"{sid} level {level} (capo {tab.capo})", tab)
            timing_rows.append(timing_row(sid, str(level), tab, ls))
            print(
                f"{sid} L{level} capo {tab.capo} difficulty {s.difficulty:.3f} "
                f"melody {s.melody_coverage:.0%} events {n_events} {elapsed:.2f} s"
            )

    for path, rows in (
        (OUT / "monotonicity.csv", mono_rows),
        (OUT / "capo_costs.csv", capo_rows),
        (OUT / "timing.csv", timing_rows),
    ):
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(path.relative_to(ROOT))
    print(f"tabs and viewer pages: {OUT_DATA.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
