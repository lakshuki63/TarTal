"""Time the listen pipeline per step on the first 3 manifest songs: cold run, then cached run.

    uv run --extra models python scripts/listen_timings.py [--out timings.md] [-n 3]

Uses a fresh cache under data/results/02-listen-pipeline/ (gitignored) so the cold run is real.
Writes only numbers and labels: no audio, no full lead sheets.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tartal.listen.pipeline import listen  # noqa: E402
from tartal.paths import data_dir  # noqa: E402

STEPS = ("audio", "separate", "beats", "melody", "chroma", "chords", "bass", "fallback_notes")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "results/02-listen-pipeline/timings.md")
    ap.add_argument("-n", type=int, default=3)
    args = ap.parse_args()

    songs_dir = data_dir() / "songs"
    with (songs_dir / "manifest.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (songs_dir / r["source"]).exists()][: args.n]
    cache_root = data_dir() / "results" / "02-listen-pipeline" / "cache"
    shutil.rmtree(cache_root, ignore_errors=True)

    lines = [
        "# Stage 2 · listen pipeline timings",
        "",
        f"- Date: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC · fresh cache · GPU RTX 3050 6 GB",
        "- Seconds per step on the cold run; `-` = step not needed for this song.",
        "- Peak VRAM in MB in brackets (torch allocator; Basic Pitch runs on CPU via ONNX).",
        "",
        "| Song | Length (s) | " + " | ".join(STEPS) + " | Cold total | Cached run |",
        "|---|---:|" + "---:|" * (len(STEPS) + 2),
    ]
    notes = ["", "## What came out", ""]
    for r in rows:
        path = songs_dir / r["source"]
        cold = listen(path, cache_root=cache_root)
        t0 = time.perf_counter()
        warm = listen(path, cache_root=cache_root)
        warm_s = time.perf_counter() - t0
        assert warm.cached
        by = {t.name: t for t in cold.timings}
        cells = [f"{by[s].seconds:.1f} ({by[s].peak_mb:.0f})" if s in by else "-" for s in STEPS]
        total = by["total"].seconds
        ls = cold.leadsheet
        lines.append(
            f"| {r['id']} | {ls.audio.duration_s:.1f} | "
            + " | ".join(cells)
            + f" | {total:.1f} | {warm_s:.2f} |"
        )
        chords = [c.label for c in ls.chords if c.label != "N"]
        key = f"{ls.tonic.pc if ls.tonic else '-'} {ls.key.mode if ls.key else '-'}"
        notes += [
            f"- **{r['id']}** ({r['category']}): {ls.tempo_bpm:.1f} bpm, "
            f"{ls.meter.beats_per_bar} beats/bar, key pc/mode {key}; "
            f"{len(ls.melody.notes)} melody notes from "
            f"{sorted(set(ls.melody.source_by_section.values()))}; "
            f"{len(ls.chords)} chord spans ({len(set(chords))} distinct); "
            f"{len(ls.bass)} bass notes; {len(ls.sections)} sections "
            f"{''.join(s.label for s in ls.sections)}.",
        ]
        notes += [f"  - warning: {w}" for w in ls.warnings]
        print(lines[-1], flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines + notes) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
