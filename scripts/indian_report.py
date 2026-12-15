"""Stage 6 report: Indian features on the manifest songs (+ the golden clip).

Per song, Listen runs in Indian mode (``on`` for manifest category ``indian``, ``auto`` otherwise),
from the cached model steps (no GPU when the song was listened before); then levels 1, 3 and 5 are
arranged (capo auto: Sa-capo prior) and written for listening.

Writes (songs by manifest id only, numbers only):
- ``results/06-indian-music/sa.csv``: Sa (name, Hz, confidence), the Western key estimate, the
  Sa-aligned capo and the capo chosen per level; the owner's ``sa`` column if the manifest has one
- ``results/06-indian-music/drone.csv``: drone share, held-tone share, whether ``auto`` turns on
- ``results/06-indian-music/ornaments.csv``: melody notes and ornaments found by gamak segmentation
- ``results/06-indian-music/slides.csv``: "% glides as slides" per song and level
- ``results/06-indian-music/timing.csv``: timing report per song and level (rests must stay 1.0)
- ``data/results/06-indian-music/``: tab JSON + alphaTex + viewer HTML per song and level
  (gitignored: tabs of copyrighted songs stay local)

Listen's lead-sheet cache holds one variant per song: the default (``auto``) lead sheets are
rebuilt at the end, so other reports read what they read before.

    uv run python scripts/indian_report.py [--span 100] [--scale 648]
"""

from __future__ import annotations

import argparse
import csv
import glob
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from tartal.arrange.arranger import arrange
from tartal.arrange.capo import sa_capo
from tartal.eval.indian import glide_slides
from tartal.eval.timing import timing_report
from tartal.indian.config import indian_config
from tartal.indian.drone import drone_ratio, drone_regions, held_tone_share
from tartal.listen.audio import sha256_file
from tartal.listen.pipeline import listen
from tartal.listen.tonic import estimate_key
from tartal.render.alphatex import render_alphatex
from tartal.render.html import viewer_page
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet

ROOT = Path(__file__).resolve().parents[1]
OUT = "06-indian-music"
LEVELS = (1, 3, 5)
PC = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def songs() -> list[dict[str, str]]:
    """Golden clip (auto and forced on) + manifest rows whose audio exists."""
    golden = "tests/fixtures/golden.wav"
    out = [
        {"id": "golden", "category": "western", "source": "", "path": golden},
        # forced on: the "% glides as slides" check on the golden data (spec)
        {"id": "golden.on", "category": "indian", "source": "", "path": golden},
    ]
    manifest = ROOT / "data" / "songs" / "manifest.csv"
    if manifest.exists():
        with manifest.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                audio = manifest.parent / row["source"]
                if audio.exists():
                    out.append(row | {"path": str(audio)})
    return out


def held_tone(audio: Path, ls: LeadSheet) -> float:
    """Max held-tone share of the cached chroma inside the drone regions (0 without regions)."""
    regions = drone_regions(ls.chords, ls.grid.n_slots, ls.meter.beats_per_bar * ls.grid.subdiv)
    files = glob.glob(str(ROOT / "data" / "cache" / sha256_file(audio) / "chroma@*.npz"))
    if not regions or not files:
        return 0.0
    z = np.load(files[0])
    beat_t = np.array([b.t for b in ls.beats])
    from tartal.listen.grid import slot_to_time

    mask = np.zeros(len(z["t"]), dtype=bool)
    for r in regions:
        a, b = (slot_to_time(s, beat_t, ls.grid.subdiv) for s in (r.start_slot, r.end_slot))
        mask |= (z["t"] >= a) & (z["t"] < b)
    return float(held_tone_share(z["chroma"][mask]).max(initial=0.0)) if mask.any() else 0.0


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--span", type=float, default=100.0)
    ap.add_argument("--scale", type=float, default=648.0)
    args = ap.parse_args()
    out_dir, out_data = ROOT / "results" / OUT, ROOT / "data" / "results" / OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    out_data.mkdir(parents=True, exist_ok=True)
    profile = HandProfile(max_span_mm=args.span, scale_length_mm=args.scale)
    cfg = indian_config()

    sa_rows, drone_rows, orn_rows, slide_rows, timing_rows = [], [], [], [], []
    for row in songs():
        sid, audio = row["id"], ROOT / row["path"]
        base = listen(audio).leadsheet  # default (auto) lead sheet
        mode = "on" if row.get("category") == "indian" else "auto"
        ls = listen(audio, indian_mode=mode).leadsheet  # type: ignore[arg-type]
        spb = base.meter.beats_per_bar * base.grid.subdiv
        ratio = drone_ratio(drone_regions(base.chords, base.grid.n_slots, spb), base.grid.n_slots)
        tone = held_tone(audio, base)
        drone_rows.append(
            {
                "song": sid,
                "category": row.get("category", ""),
                "drone_share": round(ratio, 3),
                "held_tone_share": round(tone, 3),
                "auto_on": ratio > cfg.drone.auto_ratio and tone >= cfg.drone.tone_share,
                "drone_in_leadsheet": round(drone_ratio(ls.drone, ls.grid.n_slots), 3),
            }
        )
        indian = ls.key is not None and ls.key.mode == "raga" and ls.tonic is not None
        cache = ROOT / "data" / "cache" / sha256_file(audio)
        chroma_files = glob.glob(str(cache / "chroma@*.npz"))
        western = None
        if chroma_files:
            western = estimate_key(np.load(chroma_files[0])["chroma"].mean(axis=0))[0]
        kinds = Counter(n.ornament.type for n in ls.melody.notes if n.ornament is not None)
        orn_rows.append(
            {
                "song": sid,
                "indian": indian,
                "notes": len(ls.melody.notes),
                **{k: kinds.get(k, 0) for k in ("slide", "vibrato", "bend", "grace")},
            }
        )
        sa_row: dict[str, object] = {
            "song": sid,
            "category": row.get("category", ""),
            "indian": indian,
            "sa": PC[ls.tonic.pc] if indian and ls.tonic else "",
            "sa_hz": ls.tonic.hz if indian and ls.tonic else "",
            "sa_conf": ls.tonic.confidence if indian and ls.tonic else "",
            "raga_pcs": " ".join(PC[p] for p in ls.key.allowed_pcs) if indian and ls.key else "",
            "western_key": PC[western.pc] if western else "",
            "owner_sa": row.get("sa", ""),
            "sa_capo": sa_capo(ls.tonic.pc) if indian and ls.tonic else "",
        }
        for level in LEVELS:
            tab = arrange(ls, profile, level, ArrangeOptions())
            name = f"{sid}.indian.level{level}"
            text = render_alphatex(tab, title=f"{sid} level {level}")
            (out_data / f"{name}.tab.json").write_text(tab.model_dump_json(indent=1), "utf-8")
            (out_data / f"{name}.alphatex").write_text(text, "utf-8")
            (out_data / f"{name}.html").write_text(viewer_page(text, name), "utf-8")
            sa_row[f"capo_L{level}"] = tab.capo
            g = glide_slides(tab, ls)
            techs = Counter(
                n.technique.split(":")[0]
                for b in tab.bars
                for e in b.events
                for n in e.notes
                if n.technique
            )
            roles = Counter(n.role for b in tab.bars for e in b.events for n in e.notes)
            slide_rows.append(
                {
                    "song": sid,
                    "level": level,
                    "glides": g.glides,
                    "slides": g.slides,
                    "rate": "" if g.rate is None else g.rate,
                    **dict(techs),
                    "drone_notes": roles.get("drone", 0),
                }
            )
            timing_rows.append(
                {"song": sid, "level": level, "capo": tab.capo, **asdict(timing_report(tab, ls))}
            )
        sa_rows.append(sa_row)
        print(
            f"{sid}: indian={indian} sa={sa_row['sa']} drone={ratio:.2f} tone={tone:.2f}",
            dict(kinds),
        )

    write_csv(out_dir / "sa.csv", sa_rows)
    write_csv(out_dir / "drone.csv", drone_rows)
    write_csv(out_dir / "ornaments.csv", orn_rows)
    write_csv(out_dir / "slides.csv", slide_rows)
    write_csv(out_dir / "timing.csv", timing_rows)
    for row in songs():  # restore the default lead sheets in the cache
        listen(ROOT / row["path"])
    print(f"wrote {out_dir} and {out_data}")


if __name__ == "__main__":
    main()
