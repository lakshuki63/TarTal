"""Span (mm) of a 4-fret stretch (frets n..n+4) at each neck position for common scale lengths.

Writes results/03-hand-model/span_table.csv: the evidence that the same fret pattern needs a very
different hand span depending on where it sits on the neck and on the guitar.
    uv run python scripts/span_table.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from tartal.hand.geometry import span_mm

SCALES = (580, 628, 648, 650)
OUT = Path(__file__).resolve().parents[1] / "results" / "03-hand-model" / "span_table.csv"


def main(out: Path = OUT) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["low_fret", "high_fret", *[f"span_mm_L{s}" for s in SCALES]])
        for n in range(1, 13):
            w.writerow([n, n + 4, *[f"{span_mm([n, n + 4], s):.1f}" for s in SCALES]])
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
