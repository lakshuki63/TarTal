"""Stage 5 report: levels 1-5 x cached songs with capo search, for monotonicity and the playtest.

Writes (songs by manifest id only):
- ``results/<out>/monotonicity.csv``: difficulty and its components per song and level
- ``results/<out>/capo_costs.csv``: total cost per capo 0-7 per song and level
- ``results/<out>/timing.csv``: does the tab play at the song's timestamps, with its pauses
  (``eval.timing.timing_report``), per song and level, plus the raw melody (``melody`` row)
- ``results/<out>/register.csv``: capo, melody notes per string, phrases moved by an octave, single
  notes folded or left out, per song and level
- ``data/results/<out>/``: tab JSON + alphaTex + viewer HTML per song and level, and
  ``<id>.melody.*``: the lead-sheet melody alone, at its real pitch on the whole neck, to tell a
  Listen error (melody page wrong) from an arranger error (only a level page wrong).
  Gitignored: tabs stay local.

    uv run python scripts/levels_report.py [--span 100] [--scale 648] [--out 05-levels-capo]

``--out`` names the folder under ``results/`` and ``data/results/`` (a later branch reruns the
report without overwriting stage 5's committed results).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from dataclasses import asdict
from pathlib import Path

from tartal.arrange.arranger import arrange, arrange_with_capo
from tartal.eval.difficulty import components
from tartal.eval.timing import timing_report
from tartal.hand.levels import level_config
from tartal.render.alphatex import render_alphatex
from tartal.render.html import viewer_page
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arrange_timings import cached_leadsheets

ROOT = Path(__file__).resolve().parents[1]
LEVELS = (1, 2, 3, 4, 5)
COMPONENTS = ("span", "fingers", "barres", "fast", "position", "density")


def monotone(prev: float | None, cur: float) -> str:
    """'<' harder than the level below; 'tie' within 0.001 (allowed when the level adds nothing)."""
    if prev is None:
        return ""
    if prev < cur:
        return "<"
    return "tie" if prev - cur <= 1e-3 else "NOT <"


def register_row(sid: str, level: int, tab: TabIR) -> dict[str, object]:
    """Where the melody is played (the counts come from the arranger's own warnings)."""
    text = " ".join(tab.warnings)

    def count(pattern: str) -> int:
        m = re.search(pattern, text)
        return int(m[1]) if m else 0

    whole = re.search(r"melody played (.+?) to fit", text)
    strings = [n.string for b in tab.bars for e in b.events for n in e.notes if n.role == "melody"]
    return {
        "song": sid,
        "level": level,
        "capo": tab.capo,
        "whole_song": whole[1] if whole else "",
        "phrases_moved": count(r"(\d+) of \d+ melody phrases"),
        "notes_folded": count(r"(\d+) melody notes moved by a further"),
        "notes_dropped": count(r"(\d+) melody notes left out"),
        **{f"string{s}": strings.count(s) for s in range(1, 7)},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=float, default=100.0, help="max hand span (mm)")
    ap.add_argument("--scale", type=float, default=648.0, help="scale length (mm)")
    ap.add_argument("--out", default="05-levels-capo", help="results folder name")
    args = ap.parse_args()
    out_dir = ROOT / "results" / args.out
    out_data = ROOT / "data" / "results" / args.out
    profile = HandProfile(max_span_mm=args.span, scale_length_mm=args.scale)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_data.mkdir(parents=True, exist_ok=True)

    mono_rows: list[dict[str, object]] = []
    capo_rows: list[dict[str, object]] = []
    timing_rows: list[dict[str, object]] = []
    register_rows: list[dict[str, object]] = []

    def write_pages(name: str, title: str, tab: TabIR) -> None:
        text = render_alphatex(tab, title=title)
        (out_data / f"{name}.tab.json").write_text(tab.model_dump_json(indent=1), "utf-8")
        (out_data / f"{name}.alphatex").write_text(text, "utf-8")
        (out_data / f"{name}.html").write_text(viewer_page(text, name), "utf-8")

    def timing_row(sid: str, level: str, tab: TabIR, ls: LeadSheet) -> dict[str, object]:
        r = timing_report(tab, ls)
        return {"song": sid, "level": level, "capo": tab.capo, **asdict(r)}

    # the melody page shows what Listen heard: no level limits, so (almost) no octave is moved
    whole_neck = level_config(5).model_copy(
        update={"max_fret": 24, "melody_strings": [1, 2, 3, 4, 5, 6]}
    )
    for sid, ls in cached_leadsheets():
        raw = arrange_with_capo(
            ls, profile, 5, ArrangeOptions(capo=0, texture="melody"), 0, whole_neck
        )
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
            register_rows.append(register_row(sid, level, tab))
            print(
                f"{sid} L{level} capo {tab.capo} difficulty {s.difficulty:.3f} "
                f"melody {s.melody_coverage:.0%} events {n_events} {elapsed:.2f} s"
            )

    for path, rows in (
        (out_dir / "monotonicity.csv", mono_rows),
        (out_dir / "capo_costs.csv", capo_rows),
        (out_dir / "timing.csv", timing_rows),
        (out_dir / "register.csv", register_rows),
    ):
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(path.relative_to(ROOT))
    print(f"tabs and viewer pages: {out_data.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
