"""Stage 8 report: the four systems on the dev songs, and what the k-best search offers.

``systems`` writes ``results/08-rerank-baselines/systems.csv`` (one row per song x system x level x
hand span, every metric of ``tartal eval``) and ``systems.monotonicity.csv``. ``full`` and
``nohand`` run for hand spans 80 and 100 mm; ``chords`` and ``naive`` do not depend on the hand, so
once. The tabs stay local, one folder per system and span that ``tartal eval`` can read:
``data/results/08-rerank-baselines/<system>-<span>/<song>.level<N>.tab.json``.
Needs the lead sheets in ``data/cache`` and, for ``naive``, the cached full-mix notes (run
``tartal arrange <leadsheet> --system naive --audio <song>`` once per song).

``kbest`` writes ``kbest.csv``: search time for k = 20 over the whole song, and how much the
versions of one section (P3) differ from the default tab. Runs alone, one job at a time: timings.

    uv run python scripts/systems_report.py systems [--songs golden,S01,...] [--workers 5]
    uv run python scripts/systems_report.py kbest [--songs golden,S06,S10]
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from pathlib import Path

from tartal.arrange.arranger import alternatives, arrange
from tartal.eval.baselines import chords_only, naive_tab, no_hand_model
from tartal.eval.metrics import difficulty_from_notes, monotonicity
from tartal.eval.run import COLUMNS, MONO_COLUMNS, evaluate, write_csv
from tartal.listen.fullmix import cached_fullmix_notes
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arrange_timings import cached_leadsheets

ROOT = Path(__file__).resolve().parents[1]
NAME = "08-rerank-baselines"
OUT, DATA = ROOT / "results" / NAME, ROOT / "data" / "results" / NAME
LEVELS = (1, 3, 5)
SPANS = (80, 100)
SYSTEMS = ("chords", "naive", "nohand", "full")
SONGS = "golden,S01,S02,S06,S09,S10"
KBEST_COLUMNS = [
    "song", "level", "capo", "duration_s", "events", "search_s", "versions",
    "section_events", "changed_median", "changed_max", "cost_gap_first", "cost_gap_last",
]  # fmt: skip


def run_job(job: tuple[str, LeadSheet, str, int, int]) -> tuple[list[dict[str, object]], float]:
    """Arrange and score one tab (``nohand`` for both spans: its notes ignore the hand)."""
    song, ls, system, level, span = job
    t = time.perf_counter()
    profile = HandProfile(max_span_mm=span)
    if system == "full":
        tab = arrange(ls, profile, level)
    elif system == "nohand":
        tab = no_hand_model(ls, profile, level)
    elif system == "chords":
        tab = chords_only(ls, profile, level)
    else:
        notes = cached_fullmix_notes(ls.audio.sha256)
        if notes is None:
            raise FileNotFoundError(f"{song}: no cached full-mix notes, see --system naive")
        tab = naive_tab(notes, ls, profile, level)
    rows = []
    for s in SPANS if system == "nohand" else (span,):
        one = tab.model_copy(update={"profile": HandProfile(max_span_mm=s)})
        folder = DATA / f"{system}-{s}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{song}.level{level}.tab.json"
        path.write_text(one.model_dump_json(indent=1), "utf-8")
        rows.append(evaluate(one, ls, song=song, system=system))
    return rows, time.perf_counter() - t


def systems(songs: list[tuple[str, LeadSheet]], workers: int) -> None:
    jobs = [
        (song, ls, system, level, span)
        for song, ls in songs
        for system in SYSTEMS
        for level in LEVELS
        for span in (SPANS if system == "full" else (100,))
    ]
    jobs.sort(key=lambda j: (j[2] in ("full", "nohand"), j[1].audio.duration_s, j[3]), reverse=True)
    rows: list[dict[str, object]] = []
    with ProcessPoolExecutor(workers) as pool:
        for job, (new, seconds) in zip(jobs, pool.map(run_job, jobs), strict=True):
            rows += new
            print(job[0], job[2], f"L{job[3]}", job[4], f"{seconds:.1f} s", flush=True)
    ids = [s for s, _ in songs]
    order = {
        (song, system): (i, k) for i, song in enumerate(ids) for k, system in enumerate(SYSTEMS)
    }
    rows.sort(
        key=lambda r: (order[str(r["song"]), str(r["system"])], r["profile_span"], r["level"])
    )
    mono = []
    for song in ids:
        for system in SYSTEMS:
            for span in SPANS if system in ("full", "nohand") else (100,):
                tabs = {
                    lv: TabIR.model_validate_json(
                        (DATA / f"{system}-{span}" / f"{song}.level{lv}.tab.json").read_text(
                            "utf-8"
                        )
                    )
                    for lv in LEVELS
                }
                mono.append(
                    {
                        "song": song,
                        "system": f"{system}-{span}",
                        "levels": " ".join(map(str, LEVELS)),
                        "difficulties": " ".join(
                            f"{difficulty_from_notes(t):.4f}" for t in tabs.values()
                        ),
                        "monotonicity": monotonicity(tabs),
                    }
                )
    write_csv(OUT / "systems.csv", rows, COLUMNS)
    write_csv(OUT / "systems.monotonicity.csv", mono, MONO_COLUMNS)
    print(f"{len(rows)} rows -> {(OUT / 'systems.csv').relative_to(ROOT)}")


def _events(tab: TabIR, section: str | None = None) -> dict[int, list[tuple[int, int]]]:
    return {
        e.slot: [(n.string, n.fret) for n in e.notes]
        for b in tab.bars
        if section is None or b.section == section
        for e in b.events
    }


def kbest(songs: list[tuple[str, LeadSheet]]) -> None:
    rows: list[dict[str, object]] = []
    profile, options = HandProfile(), ArrangeOptions(capo=0, k_best=20)
    for song, ls in songs:
        for level in LEVELS:
            best_s = float("inf")
            for _ in range(3):  # the laptop jitters: best of three
                t = time.perf_counter()
                list(islice(alternatives(ls, profile, level, options), 2))
                best_s = min(best_s, time.perf_counter() - t)
            base, *others = alternatives(ls, profile, level, options, section="P3")
            ref = _events(base, "P3")
            changed = []
            for tab in others:
                new = _events(tab, "P3")
                changed.append(sum(ref.get(s) != new.get(s) for s in ref.keys() | new.keys()))
            gaps = [t.summary.total_cost - base.summary.total_cost for t in others]
            rows.append(
                {
                    "song": song,
                    "level": level,
                    "capo": 0,
                    "duration_s": round(ls.audio.duration_s, 1),
                    "events": len(_events(base)),
                    "search_s": round(best_s, 2),
                    "versions": len(others),
                    "section_events": len(ref),
                    "changed_median": statistics.median(changed) if changed else 0,
                    "changed_max": max(changed, default=0),
                    "cost_gap_first": round(gaps[0], 3) if gaps else 0.0,
                    "cost_gap_last": round(gaps[-1], 3) if gaps else 0.0,
                }
            )
            print(rows[-1], flush=True)
    write_csv(OUT / "kbest.csv", rows, KBEST_COLUMNS)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=("systems", "kbest"))
    ap.add_argument("--songs", default=SONGS)
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    known = dict(cached_leadsheets())
    songs = [(s, known[s]) for s in args.songs.split(",")]
    if args.part == "systems":
        systems(songs, args.workers)
    else:
        kbest(songs)


if __name__ == "__main__":
    main()
