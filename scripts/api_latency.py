"""Time GET /tab without the memo -> results/09-backend/tab_latency.csv. Run it alone.

    uv run python scripts/api_latency.py [--songs golden,S06,S10] [--levels 1,3,5]

Per song and level: capo ``auto`` (0-7 searched) and one fixed capo, best of ``--repeat`` runs.
"""

from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

from tartal.arrange.arranger import arrange
from tartal.listen.audio import sha256_file
from tartal.paths import REPO_ROOT, data_dir
from tartal.render.alphatex import render_alphatex
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabResponse


def lead_sheet(song: str) -> LeadSheet:
    if song == "golden":
        path = REPO_ROOT / "tests/golden/golden.leadsheet.json"
    else:
        with (data_dir() / "songs/manifest.csv").open(encoding="utf-8") as f:
            source = next(r["source"] for r in csv.DictReader(f) if r["id"] == song)
        sha = sha256_file(data_dir() / "songs" / source)
        path = data_dir() / "cache" / sha / "leadsheet@1.0.json"
    return LeadSheet.model_validate_json(path.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--songs", default="golden,S06,S10")
    ap.add_argument("--levels", default="1,3,5")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "results/09-backend/tab_latency.csv")
    args = ap.parse_args()
    rows = []
    for song in args.songs.split(","):
        ls = lead_sheet(song)
        for level in map(int, args.levels.split(",")):
            seconds = {}
            for capo in ("auto", 0):
                times = []
                for _ in range(args.repeat):
                    t0 = time.perf_counter()
                    tab = arrange(ls, HandProfile(level=level), level, ArrangeOptions(capo=capo))
                    TabResponse(tab=tab, alphatex=render_alphatex(tab)).model_dump_json()
                    times.append(time.perf_counter() - t0)
                seconds[capo] = min(times)
            rows.append(
                [song, round(ls.audio.duration_s), level, *(f"{s:.2f}" for s in seconds.values())]
            )
            print(*rows[-1], flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["song", "duration_s", "level", "capo_auto_s", "capo_fixed_s"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
