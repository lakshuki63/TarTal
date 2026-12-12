"""Fit Fitts-law coefficients (a, b) from your own timed hand moves.

CSV columns: D_mm (distance moved), W_mm (target fret width), time_s (measured move time).
    uv run python scripts/fit_fitts.py moves.csv
Put the printed values in the hand profile's ``fitts`` block (defaults a = 0.10, b = 0.12).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from tartal.hand.fitts import fit_fitts


def main(path: str) -> tuple[float, float]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    a, b = fit_fitts(
        [float(r["D_mm"]) for r in rows],
        [float(r["W_mm"]) for r in rows],
        [float(r["time_s"]) for r in rows],
    )
    print(f"n={len(rows)}  a={a:.4f} s  b={b:.4f} s/bit")
    return a, b


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: fit_fitts.py moves.csv")
    main(sys.argv[1])
