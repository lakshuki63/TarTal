"""``tartal bench``: every system x level x hand span on every song, plus ablations (stage 12).

Steps, driven by ``configs/benchmark.yaml``:

1. ``load_songs``: one frozen lead sheet per manifest song (``data/results/<name>/leadsheets/``).
   A missing one is made by Listen, which reuses the song's cached steps. Indian songs also get a
   sheet with Indian mode forced on, for that ablation.
2. ``run_jobs``: arrange and score (CPU, one process per tab). A song that fails anywhere is
   dropped from every system, so comparisons stay paired, and is listed with its reason.
3. ``run_benchmark``: raw rows -> ``data/results/<name>/benchmark.csv`` (local), then tables,
   tests and figures (``eval.report``, ``eval.figures``).

Every row carries the git commit, a hash of ``configs/`` and the Listen version. Song ids only:
titles, lead sheets and tabs never reach the committed outputs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import subprocess
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from tartal import __version__
from tartal.arrange.arranger import arrange
from tartal.config import CONFIG_DIR
from tartal.listen.fullmix import cached_fullmix_notes
from tartal.paths import REPO_ROOT, data_dir
from tartal.schema import ArrangeOptions, HandProfile, LeadSheet, TabIR

from . import metrics
from .baselines import chords_only, naive_tab, no_hand_model
from .run import COLUMNS, LEADSHEET_FILE, evaluate, write_csv

System = Literal["full", "nohand", "chords", "naive"]
Ablation = Literal["capo", "indian"]
Row = dict[str, Any]
Log = Callable[[str], None]

ID_COLUMNS = ["experiment", "group", "split", "duration_s"]
EXTRA_COLUMNS = ["n_shapes", "reach_own", "fast_per_min"]
PROVENANCE = ["git_sha", "config_hash", "listen_version", "tartal_version"]
RAW_COLUMNS = [*ID_COLUMNS, *COLUMNS, *EXTRA_COLUMNS, *PROVENANCE]


class BenchConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    dev_songs: list[str] = []
    exclude: dict[str, str] = {}
    levels: list[int] = Field(min_length=1)
    systems: list[System] = Field(min_length=1)
    scale_length_mm: float = Field(gt=0)
    spans: list[float] = Field(min_length=1)
    small_spans: list[float] = []
    ablation_span: float
    ablations: list[Ablation] = []
    example_bars: tuple[int, int] = (0, 4)

    @model_validator(mode="after")
    def _consistent(self) -> BenchConfig:
        if "full" not in self.systems:
            raise ValueError("systems must include full: everything is compared with it")
        if self.ablation_span not in self.spans:
            raise ValueError("ablation_span must be one of spans")
        if set(self.spans) & set(self.small_spans):
            raise ValueError("a span is either in spans or in small_spans")
        return self


def load_bench_config(path: Path) -> BenchConfig:
    return BenchConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Song:
    id: str
    group: str  # indian | western
    split: str  # dev | test
    sheet: LeadSheet
    indian_sheet: LeadSheet | None = None  # Listen with Indian mode forced on
    mix_notes: np.ndarray | None = None  # full-mix transcription, for the naive system


@dataclass(frozen=True)
class Job:
    """One tab to arrange, scored once per (level, span) in ``score``."""

    song: Song
    variant: str  # a system, or full.capo0 / full.indian_on / full.indian_off
    level: int
    span: float
    score: tuple[tuple[int, float], ...]


@dataclass
class BenchResult:
    rows: list[Row]
    excluded: dict[str, str] = field(default_factory=dict)


# --- songs --------------------------------------------------------------------------------------


def _indian_sheet(audio: Path) -> LeadSheet:
    """Lead sheet with Indian mode on; the song's normal cached lead sheet is left as it was."""
    from tartal.listen.audio import sha256_file
    from tartal.listen.pipeline import listen

    normal = data_dir() / "cache" / sha256_file(audio) / LEADSHEET_FILE
    before = normal.read_bytes() if normal.exists() else None
    try:
        return listen(audio, indian_mode="on").leadsheet
    finally:
        if before is not None:
            normal.write_bytes(before)


def _frozen(path: Path, sha: str | None, make: Callable[[], LeadSheet] | None) -> LeadSheet:
    """The frozen lead sheet, made (and frozen) if missing or if the song's audio changed."""
    if path.exists():
        ls = LeadSheet.model_validate_json(path.read_text(encoding="utf-8"))
        if sha is None or ls.audio.sha256 == sha:
            return ls
    if make is None:
        raise FileNotFoundError("no audio file and no frozen lead sheet")
    ls = make()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ls.model_dump_json(indent=1), encoding="utf-8")
    return ls


def _load_song(row: dict[str, str], cfg: BenchConfig, folder: Path) -> Song:
    from tartal.listen.audio import sha256_file
    from tartal.listen.fullmix import fullmix_notes
    from tartal.listen.pipeline import listen

    song, group = row["id"], (row.get("category") or "").strip().lower()
    if group not in ("indian", "western"):
        raise ValueError(f"manifest category must be indian or western, got {group!r}")
    audio = data_dir() / "songs" / row["source"]
    here = audio.is_file()
    sha = sha256_file(audio) if here else None
    sheet = _frozen(
        folder / f"{song}.json", sha, (lambda: listen(audio).leadsheet) if here else None
    )
    if not sheet.melody.notes:
        raise ValueError("Listen found no melody")
    indian = None
    if group == "indian" and "indian" in cfg.ablations:
        indian = _frozen(
            folder / f"{song}.indian.json", sha, (lambda: _indian_sheet(audio)) if here else None
        )
    notes = None
    if "naive" in cfg.systems:
        notes = cached_fullmix_notes(sheet.audio.sha256)
        if notes is None:
            if not here:
                raise FileNotFoundError("no audio file and no cached full-mix notes")
            notes = fullmix_notes(audio)[1]
    split = "dev" if song in cfg.dev_songs else "test"
    return Song(song, group, split, sheet, indian, notes)


def load_songs(
    cfg: BenchConfig, only: Sequence[str] | None = None, relisten: bool = False, log: Log = print
) -> tuple[list[Song], dict[str, str]]:
    """(songs, {id: why it is left out}) for the manifest songs."""
    manifest = data_dir() / "songs" / "manifest.csv"
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("id")]
    if only:
        if unknown := set(only) - {r["id"] for r in rows}:
            raise ValueError(f"not in the manifest: {', '.join(sorted(unknown))}")
        rows = [r for r in rows if r["id"] in only]
    folder = data_dir() / "results" / cfg.name / "leadsheets"
    if relisten:
        for r in rows:
            for p in (folder / f"{r['id']}.json", folder / f"{r['id']}.indian.json"):
                p.unlink(missing_ok=True)
    songs: list[Song] = []
    excluded: dict[str, str] = {}
    for r in rows:
        if r["id"] in cfg.exclude:
            excluded[r["id"]] = cfg.exclude[r["id"]]
            continue
        try:
            songs.append(_load_song(r, cfg, folder))
        except Exception as e:  # one bad song must not stop the run; it is reported
            excluded[r["id"]] = f"{type(e).__name__}: {e}".replace(r["source"], "<audio>")
            log(f"{r['id']}: left out ({excluded[r['id']]})")
        else:
            log(f"{r['id']}: ready")
    return songs, excluded


# --- jobs ---------------------------------------------------------------------------------------


def build_jobs(songs: Sequence[Song], cfg: BenchConfig) -> list[Job]:
    """``full`` is arranged per span. ``nohand`` ignores the hand and ``chords``/``naive`` ignore
    hand and level, so those are arranged once and scored for each."""
    spans = (*cfg.spans, *cfg.small_spans)
    every = tuple((lv, s) for lv in cfg.levels for s in spans)
    jobs: list[Job] = []
    for song in songs:
        for system in cfg.systems:
            if system in ("chords", "naive"):
                jobs.append(Job(song, system, cfg.levels[0], cfg.ablation_span, every))
                continue
            for lv in cfg.levels:
                if system == "nohand":
                    at = tuple((lv, s) for s in spans)
                    jobs.append(Job(song, system, lv, cfg.ablation_span, at))
                else:
                    jobs += [Job(song, system, lv, s, ((lv, s),)) for s in spans]
        variants = ["full.capo0"] if "capo" in cfg.ablations else []
        if song.indian_sheet is not None:
            variants += ["full.indian_on", "full.indian_off"]
        s = cfg.ablation_span
        jobs += [Job(song, v, lv, s, ((lv, s),)) for v in variants for lv in cfg.levels]
    return jobs


def _sheet(job: Job) -> LeadSheet:
    if job.variant.startswith("full.indian"):
        assert job.song.indian_sheet is not None
        return job.song.indian_sheet
    return job.song.sheet


def make_tab(job: Job, scale_mm: float) -> TabIR:
    ls, level = _sheet(job), job.level
    profile = HandProfile(max_span_mm=job.span, scale_length_mm=scale_mm, level=level)
    match job.variant:
        case "chords":
            return chords_only(ls, profile, level)
        case "naive":
            assert job.song.mix_notes is not None
            return naive_tab(job.song.mix_notes, ls, profile, level)
        case "nohand":
            return no_hand_model(ls, profile, level)
        case "full.capo0":
            return arrange(ls, profile, level, ArrangeOptions(capo=0))
        case "full.indian_off":
            return arrange(ls, profile, level, ArrangeOptions(indian_mode="off"))
        case "full" | "full.indian_on":
            return arrange(ls, profile, level)
    raise ValueError(f"unknown variant {job.variant!r}")


def score_row(tab: TabIR, ls: LeadSheet, song: Song, variant: str) -> Row:
    """``tartal eval`` metrics plus the ones the benchmark needs. An empty tab has no reach,
    difficulty or fast moves (nan) instead of a perfect score."""
    row: Row = evaluate(tab, ls, song=song.id, system=variant)
    span = tab.profile.max_span_mm
    row["n_shapes"] = sum(sum(n.fret > 0 for n in e.notes) >= 2 for b in tab.bars for e in b.events)
    row["reach_own"] = metrics.reach_rate(tab, (span,))[span]
    row["fast_per_min"] = round(row["fast_moves"] / ls.audio.duration_s * 60, 4)
    if row["n_events"] == 0:
        for k in ("reach_own", "fast_per_min", "difficulty", "reach_80", "reach_100", "reach_120"):
            row[k] = math.nan
    return row


def run_job(args: tuple[Job, float]) -> tuple[list[Row], str | None]:
    """(rows, error). Runs in a worker process, so an error comes back as text."""
    job, scale_mm = args
    try:
        tab, ls = make_tab(job, scale_mm), _sheet(job)
        rows = []
        for level, span in job.score:
            profile = tab.profile.model_copy(update={"max_span_mm": span, "level": level})
            one = tab.model_copy(update={"profile": profile, "level": level})
            rows.append(score_row(one, ls, job.song, job.variant))
        return rows, None
    except Exception as e:
        return [], f"{job.variant} level {job.level}: {type(e).__name__}: {e}"


def _experiment(variant: str, span: float, cfg: BenchConfig) -> str:
    if "." in variant:
        return "ablation"
    return "main" if span in cfg.spans else "small_hands"


def run_jobs(
    songs: Sequence[Song], cfg: BenchConfig, workers: int = 1, log: Log = print
) -> BenchResult:
    jobs = build_jobs(songs, cfg)
    # longest songs first, so one long job does not run alone at the end
    jobs.sort(key=lambda j: (-j.song.sheet.audio.duration_s, j.song.id, j.variant, j.level, j.span))
    args = [(j, cfg.scale_length_mm) for j in jobs]
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            results = list(pool.map(run_job, args))
    else:
        results = [run_job(a) for a in args]
    excluded: dict[str, str] = {}
    rows: list[Row] = []
    for job, (new, error) in zip(jobs, results, strict=True):
        if error is not None:
            excluded.setdefault(job.song.id, error)
            log(f"{job.song.id}: left out ({error})")
        for r in new:
            r |= {
                "experiment": _experiment(job.variant, r["profile_span"], cfg),
                "group": job.song.group,
                "split": job.song.split,
                "duration_s": round(job.song.sheet.audio.duration_s, 1),
                "listen_version": _sheet(job).provenance.models.get("listen", ""),
            }
            rows.append(r)
    rows = [r for r in rows if r["song"] not in excluded]
    rows.sort(key=lambda r: (r["song"], r["system"], r["profile_span"], r["level"]))
    return BenchResult(rows, excluded)


# --- provenance and the whole run ---------------------------------------------------------------


def git_sha(repo: Path = REPO_ROOT) -> str:
    """Commit of the code, with ``-dirty`` if tracked code or configs differ from it."""

    def git(*args: str) -> str:
        out = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()

    try:
        sha = git("rev-parse", "--short=12", "HEAD")
        changed = git("status", "--porcelain", "--untracked-files=no", "--", "src", "configs")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{sha}-dirty" if changed else sha


def config_hash(config_dir: Path = CONFIG_DIR) -> str:
    """Hash of every YAML in ``configs/`` (line endings normalised, so Windows = Linux)."""
    h = hashlib.sha256()
    for p in sorted(config_dir.rglob("*.yaml"), key=lambda p: p.relative_to(config_dir).as_posix()):
        h.update(p.relative_to(config_dir).as_posix().encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def run_benchmark(
    cfg: BenchConfig,
    *,
    only: Sequence[str] | None = None,
    workers: int = 1,
    relisten: bool = False,
    out_root: Path = REPO_ROOT,
    log: Log = print,
) -> BenchResult:
    """Run everything and write ``results/<name>/``, ``paper/tables/`` and ``paper/figures/``
    under ``out_root``. ``only``: a trial on some songs."""
    from .figures import write_figures
    from .report import write_report

    songs, excluded = load_songs(cfg, only, relisten, log)
    if not songs:
        raise ValueError("no usable song: " + "; ".join(f"{k}: {v}" for k, v in excluded.items()))
    log(f"arranging {len(songs)} songs")
    result = run_jobs(songs, cfg, workers, log)
    result.excluded = {**excluded, **result.excluded}
    if not result.rows:
        raise ValueError("every song failed")
    stamp = {
        "git_sha": git_sha(),
        "config_hash": config_hash(),
        "tartal_version": __version__,
    }
    for r in result.rows:
        r |= stamp
    write_csv(data_dir() / "results" / cfg.name / "benchmark.csv", result.rows, RAW_COLUMNS)

    out, paper = out_root / "results" / cfg.name, out_root / "paper"
    write_report(result.rows, cfg, out, paper / "tables")
    write_figures(result.rows, cfg, out / "figures", paper / "figures")
    used = {r["song"]: r for r in result.rows}
    info = {
        **stamp,
        "config": cfg.model_dump(mode="json"),
        "songs": {
            s: {k: r[k] for k in ("group", "split", "duration_s", "listen_version")}
            for s, r in used.items()
        },
        "excluded": result.excluded,
        "rows": len(result.rows),
    }
    (out / "run.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    return result
