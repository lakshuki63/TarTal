"""Sa (tonic) error against annotations: Saraga tracks (research only) and the owner's by-ear Sa.

Saraga is CC BY-NC-SA: keep it in ``data/saraga/`` (gitignored), never commit or ship it, report
numbers only. Each recording needs its mix audio (``<name>.mp3`` / ``.wav``) next to a tonic file
(``<name>.ctonic.txt`` or ``<name>.tonic.txt``: the tonic in Hz). Tracks are written as
``track-1``, ``track-2`` … (no titles, no audio).

    uv run --extra models python scripts/eval_tonic.py --saraga data/saraga [--out FILE.csv]
    uv run python scripts/eval_tonic.py --manifest            # songs with an ``sa`` column

``--manifest`` compares with the ``sa`` column of ``data/songs/manifest.csv`` (a note name such as
``C#`` heard by ear, or a frequency in Hz): pitch-class error in semitones (cents if Hz).
Listen runs in Indian mode (``indian_mode="on"``); on cached songs no model runs.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIO_EXT = (".mp3", ".wav", ".flac", ".m4a")
NOTE_PCS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def read_tonic(path: Path) -> float:
    """First positive number in a tonic annotation file (Hz)."""
    for tok in re.findall(r"\d+(?:\.\d+)?", path.read_text(encoding="utf-8", errors="replace")):
        if float(tok) > 0:
            return float(tok)
    raise ValueError(f"no tonic in {path}")


def find_tracks(root: Path) -> list[tuple[Path, float]]:
    """(mix audio, reference tonic Hz) for every annotated recording under ``root``, sorted."""
    out = []
    for ann in sorted([*root.rglob("*.ctonic.txt"), *root.rglob("*.tonic.txt")]):
        stem = ann.name.split(".")[0]
        audio = next(
            (ann.with_name(stem + ext) for ext in AUDIO_EXT if ann.with_name(stem + ext).exists()),
            None,
        )
        if audio is not None:
            out.append((audio, read_tonic(ann)))
    return out


def parse_sa(text: str) -> tuple[int | None, float | None]:
    """Owner's Sa: note name (``C#``, ``Bb``, ``sa=D``) -> pitch class, or a number -> Hz."""
    t = text.strip()
    if not t:
        return None, None
    try:
        return None, float(t)
    except ValueError:
        pass
    m = re.fullmatch(r"(?:sa\s*=\s*)?([A-Ga-g])([#b]?)", t)
    if not m:
        raise ValueError(f"cannot read Sa {text!r}: use a note name (C, C#, Db...) or Hz")
    pc = NOTE_PCS[m.group(1).upper()] + {"#": 1, "b": -1, "": 0}[m.group(2)]
    return pc % 12, None


def pc_error(est: int, ref: int) -> int:
    """Signed pitch-class distance in semitones, -6..5."""
    return (est - ref + 6) % 12 - 6


def main() -> None:
    from tartal.indian.tonic import cents_error
    from tartal.listen.pipeline import listen

    ap = argparse.ArgumentParser()
    ap.add_argument("--saraga", type=Path, help="folder with Saraga recordings (under data/)")
    ap.add_argument("--manifest", action="store_true", help="compare with the manifest's sa column")
    ap.add_argument("--out", type=Path, default=None, help="CSV path (default: stdout only)")
    args = ap.parse_args()
    rows: list[dict[str, object]] = []

    if args.saraga is not None:
        root = args.saraga.resolve()
        if ROOT in root.parents and (ROOT / "data") not in root.parents:
            sys.exit("keep Saraga under data/ (gitignored): it must never be committed")
        for k, (audio, ref_hz) in enumerate(find_tracks(root), start=1):
            ls = listen(audio, indian_mode="on").leadsheet
            est = ls.tonic.hz if ls.tonic else None
            err = round(cents_error(est, ref_hz), 1) if est else None
            rows.append({"track": f"track-{k}", "ref_hz": ref_hz, "sa_hz": est, "cents_err": err})

    if args.manifest:
        manifest = ROOT / "data" / "songs" / "manifest.csv"
        with manifest.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                pc_ref, hz_ref = parse_sa(row.get("sa") or "")
                audio = manifest.parent / row["source"]
                if (pc_ref is None and hz_ref is None) or not audio.exists():
                    continue
                ls = listen(audio, indian_mode="on").leadsheet
                if ls.tonic is None:
                    rows.append({"track": row["id"], "sa_hz": None})
                    continue
                rec: dict[str, object] = {"track": row["id"], "sa_hz": ls.tonic.hz}
                if hz_ref is not None:
                    err = round(cents_error(ls.tonic.hz, hz_ref), 1)
                    rec |= {"ref_hz": hz_ref, "cents_err": err}
                else:
                    rec |= {"ref_pc": pc_ref, "pc_err": pc_error(ls.tonic.pc, pc_ref or 0)}
                rows.append(rec)

    if not rows:
        sys.exit("nothing to evaluate: give --saraga DIR and/or --manifest (with an sa column)")
    keys = list(dict.fromkeys(k for r in rows for k in r))
    w = csv.DictWriter(sys.stdout, keys)
    w.writeheader()
    w.writerows(rows)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, keys)
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
