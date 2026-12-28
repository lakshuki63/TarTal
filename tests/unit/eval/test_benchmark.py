"""``tartal bench`` end to end on small made-up songs: frozen lead sheets, no audio, no models."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from tartal.cli import app
from tartal.eval import benchmark as bm
from tartal.listen import bass
from tartal.listen.cache import Cache
from tartal.paths import REPO_ROOT

CONFIG = REPO_ROOT / "configs" / "benchmark.yaml"
MIX = np.array([[i * 0.5, i * 0.5 + 0.4, m, 0.5] for i in range(16) for m in (45.0, 60.0 + i % 5)])
runner = CliRunner()


def melody(offset: int) -> list[tuple]:
    steps = [0, 2, 4, 5, 7, 5, 4, 2]
    notes = [(4 * i, 4, 60 + offset + s) for i, s in enumerate(steps)]
    # a glide into the next note, for the Indian ablation
    notes[1] = (*notes[1], {"type": "slide", "to_midi": notes[2][2], "dur_slots": 1})
    return notes


CHORDS = [(0, 16, "C:maj", 0, "maj", 0.9), (16, 16, "G:maj", 7, "maj", 0.9)]


@pytest.fixture
def data(tmp_path, monkeypatch, ls_of) -> Path:
    """A data folder with three songs: A1 (Indian), B1 (Western) and C1, whose audio is missing."""
    monkeypatch.setenv("TARTAL_DATA_DIR", str(tmp_path / "data"))
    root = tmp_path / "data"
    sheets = root / "results" / "12-benchmark" / "leadsheets"
    sheets.mkdir(parents=True)
    (root / "songs").mkdir()
    with (root / "songs" / "manifest.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "category", "source"])
        w.writerow(["A1", "Secret Title", "indian", "a.mp3"])
        w.writerow(["B1", "Other Title", "western", "b.mp3"])
        w.writerow(["C1", "Third Title", "western", "secret-name.mp3"])
    for k, song in enumerate(("A1", "B1")):
        ls = ls_of(melody(k), CHORDS, sha=f"sha-{song}", tonic_hz=130.8)
        (sheets / f"{song}.json").write_text(ls.model_dump_json(), encoding="utf-8")
        cache = Cache(f"sha-{song}")
        cache.get_or_compute("fullmix_notes", bass.VERSION, lambda: {"notes": MIX}, "npz")
    ls = ls_of(melody(0), CHORDS, sha="sha-A1", tonic_hz=130.8)
    (sheets / "A1.indian.json").write_text(ls.model_dump_json(), encoding="utf-8")
    return root


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_repo_config_loads() -> None:
    cfg = bm.load_bench_config(CONFIG)
    assert cfg.spans == [80, 100, 120] and cfg.levels == [1, 3, 5]


@pytest.mark.parametrize(
    "change",
    [
        {"systems": ["chords"]},
        {"ablation_span": 90.0},
        {"small_spans": [80.0]},
        {"typo": 1},
    ],
)
def test_bad_config(change) -> None:
    raw = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        bm.BenchConfig.model_validate({**raw, **change})


def test_bench_writes_every_output(data, tmp_path) -> None:
    out = tmp_path / "out"
    args = ["bench", str(CONFIG), "--out", str(out), "--workers", "1"]
    r = runner.invoke(app, args)
    assert r.exit_code == 0, r.stdout

    raw = read(data / "results" / "12-benchmark" / "benchmark.csv")
    # 4 systems x 3 levels x 5 spans per song, 3 levels of capo 0, 3 + 3 of the Indian ablation
    assert len(raw) == 2 * (4 * 3 * 5 + 3) + 6
    assert {r["experiment"] for r in raw} == {"main", "small_hands", "ablation"}
    assert all(r["git_sha"] and r["config_hash"] for r in raw)
    assert {r["song"] for r in raw if r["system"].startswith("full.indian")} == {"A1"}
    assert {r["capo"] for r in raw if r["system"] == "full.capo0"} == {"0"}

    res = out / "results" / "12-benchmark"
    info = json.loads((res / "run.json").read_text(encoding="utf-8"))
    assert set(info["songs"]) == {"A1", "B1"}
    assert set(info["excluded"]) == {"C1"}
    for name in ("per_song", "summary", "main_table", "ablations", "stats"):
        assert read(res / f"{name}.csv"), name
    for name in ("reach_vs_span", "difficulty_by_level", "example_levels"):
        assert (res / "figures" / f"{name}.png").stat().st_size > 0
        assert (out / "paper" / "figures" / f"{name}.pdf").stat().st_size > 0
    text = "".join(
        p.read_text(encoding="utf-8")
        for p in out.rglob("*")
        if p.suffix in (".csv", ".json", ".tex")
    )
    assert "Title" not in text and ".mp3" not in text
    tex = (out / "paper" / "tables" / "main.tex").read_text(encoding="utf-8")
    assert "TarTal (full)" in tex and "nan" not in tex

    # a second run gives the same files, byte for byte
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert runner.invoke(app, args).exit_code == 0
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_no_hand_model_ignores_the_hand(data) -> None:
    """``build_jobs`` arranges it once for all spans."""
    cfg = bm.load_bench_config(CONFIG)
    songs, _ = bm.load_songs(cfg, ["B1"], log=lambda _: None)
    tabs = [bm.make_tab(bm.Job(songs[0], "nohand", 5, s, ()), 648.0) for s in (60.0, 120.0)]
    assert tabs[0].bars == tabs[1].bars and tabs[0].capo == tabs[1].capo


def test_failing_song_is_dropped_from_every_system(data, monkeypatch) -> None:
    cfg = bm.load_bench_config(CONFIG)
    songs, _ = bm.load_songs(cfg, ["A1", "B1"], log=lambda _: None)
    real = bm.naive_tab

    def broken(notes, ls, *args):
        if ls.audio.sha256 == "sha-B1":
            raise ValueError("boom")
        return real(notes, ls, *args)

    monkeypatch.setattr(bm, "naive_tab", broken)
    result = bm.run_jobs(songs, cfg, log=lambda _: None)
    assert {r["song"] for r in result.rows} == {"A1"}
    assert "boom" in result.excluded["B1"]


def test_empty_tab_is_not_a_perfect_score(ls_of, tab_of) -> None:
    ls = ls_of(melody(0))
    song = bm.Song("X", "western", "test", ls)
    row = bm.score_row(tab_of([]), ls, song, "chords")
    assert math.isnan(row["reach_own"]) and math.isnan(row["difficulty"])
    assert row["note_chroma"] == 0.0


def test_changed_audio_replaces_the_frozen_sheet(tmp_path, ls_of) -> None:
    path = tmp_path / "S.json"
    old, new = ls_of(melody(0), sha="old"), ls_of(melody(1), sha="new")
    assert bm._frozen(path, "old", lambda: old) == old
    assert bm._frozen(path, None, None) == old
    assert bm._frozen(path, "new", lambda: new) == new
    assert bm._frozen(path, "new", None) == new
    with pytest.raises(FileNotFoundError):
        bm._frozen(tmp_path / "none.json", None, None)


def test_trial_run_needs_its_own_folder(data) -> None:
    assert runner.invoke(app, ["bench", str(CONFIG), "--songs", "A1"]).exit_code == 2
