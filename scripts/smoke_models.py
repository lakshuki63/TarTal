"""Smoke-test the 5 pretrained models: load, run, time, peak VRAM, free memory.

    uv run --extra models python scripts/smoke_models.py --out results/01-setup/smoke.md
    uv run --extra models python scripts/smoke_models.py data/songs/a.mp3 data/songs/b.wav

Songs: positional paths, else the first 3 rows of data/songs/manifest.csv, else a
synthetic clip (written to data/songs/, gitignored). One model on the GPU at a time.
Audio is loaded with soundfile (never torchaudio.load). Beat This! runs with dbn=False.
"""

from __future__ import annotations

import argparse
import csv
import gc
import platform
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import soxr
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tartal.listen.synth import synthetic_song  # noqa: E402
from tartal.paths import data_dir, weights_dir  # noqa: E402

DEMUCS_SEGMENT_S = 7.8  # htdemucs maximum; lower it (e.g. 4) on a 4 GB GPU


@dataclass
class Song:
    id: str
    path: Path
    audio: np.ndarray = field(repr=False)  # (n, channels) float32
    sr: int

    @property
    def duration_s(self) -> float:
        return len(self.audio) / self.sr

    def mono(self, sr: int) -> np.ndarray:
        y = self.audio.mean(axis=1)
        return y if sr == self.sr else soxr.resample(y, self.sr, sr)


@dataclass
class Row:
    song: str
    model: str
    seconds: float
    peak_mb: float
    result: str


def load_song(song_id: str, path: Path, trim_s: float | None) -> Song:
    try:
        audio, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception as e:  # e.g. m4a: needs ffmpeg (stage 2)
        raise SystemExit(f"cannot read {path} with soundfile ({e}); convert to wav/flac/mp3") from e
    if trim_s:
        audio = audio[: int(trim_s * sr)]
    return Song(song_id, path, audio, sr)


def pick_songs(paths: list[str], trim_s: float | None) -> list[Song]:
    if paths:
        return [load_song(Path(p).stem, Path(p), trim_s) for p in paths]
    songs_dir = data_dir() / "songs"
    manifest = songs_dir / "manifest.csv"
    if manifest.exists():
        with manifest.open(encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if (songs_dir / r["source"]).exists()]
        if rows:
            return [load_song(r["id"], songs_dir / r["source"], trim_s) for r in rows[:3]]
    print("no songs found in data/songs/manifest.csv: using a synthetic clip")
    songs_dir.mkdir(parents=True, exist_ok=True)
    synth = songs_dir / "synthetic_30s.wav"
    if not synth.exists():
        sf.write(str(synth), synthetic_song(30.0, 44100), 44100)
    return [load_song("SYNTH", synth, trim_s)]


def free_gpu() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()


def measure(fn: Callable[[], str]) -> tuple[float, float, str]:
    free_gpu()
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    result = fn()
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    secs = time.perf_counter() - t0
    peak = torch.cuda.max_memory_allocated() / 2**20 if torch.cuda.is_available() else 0.0
    free_gpu()
    return secs, peak, result


# ---- one function per model; each loads, runs and drops its model --------------------------


def run_demucs(song: Song, device: str, stems: dict[str, Any]) -> str:
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    model = get_model("htdemucs_6s")
    model.eval()
    sr = model.samplerate
    audio = song.audio if song.sr == sr else soxr.resample(song.audio, song.sr, sr)
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    wav = torch.from_numpy(np.ascontiguousarray(audio.T))
    ref = wav.mean(0)
    wav = (wav - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(
            model,
            wav[None],
            device=device,
            segment=DEMUCS_SEGMENT_S,
            shifts=0,
            split=True,
            overlap=0.25,
            progress=False,
        )[0]
    out = out * (ref.std() + 1e-8) + ref.mean()
    for name, src in zip(model.sources, out, strict=True):
        stems[name] = (src.mean(0).cpu().numpy(), sr)
    del model, out
    rms = {k: float(np.sqrt(np.mean(v[0] ** 2))) for k, v in stems.items()}
    return "stems " + ", ".join(f"{k}={v:.3f}" for k, v in rms.items())


def run_beat_this(song: Song, device: str) -> str:
    from beat_this.inference import Audio2Beats

    a2b = Audio2Beats(checkpoint_path="final0", device=device, dbn=False)
    sr = 22050
    beats, downbeats = a2b(song.mono(sr), sr)
    del a2b
    bpm = 60.0 / float(np.median(np.diff(beats))) if len(beats) > 1 else 0.0
    return f"{len(beats)} beats, {len(downbeats)} downbeats, ~{bpm:.1f} bpm"


def run_rmvpe(song: Song, device: str, stems: dict[str, Any]) -> str:
    from tartal.listen._rmvpe import RMVPE, SAMPLE_RATE

    # Vocals stem unless it is near-silent (instrumental), then the "other" stem.
    src = "mix"
    y, sr = song.mono(SAMPLE_RATE), SAMPLE_RATE
    for name in ("vocals", "other"):
        if name in stems and float(np.sqrt(np.mean(stems[name][0] ** 2))) > 0.01:
            (y, sr), src = stems[name], name
            break
    y16 = soxr.resample(y, sr, SAMPLE_RATE) if sr != SAMPLE_RATE else y
    y16 = np.clip(y16, -1.0, 1.0).astype(np.float32)
    model = RMVPE(weights_dir() / "rmvpe.pt", device=device)
    f0 = model.f0(y16)
    del model
    voiced = f0 > 0
    med = float(np.median(f0[voiced])) if voiced.any() else 0.0
    return f"{src}: {len(f0)} frames, voiced {voiced.mean():.0%}, median f0 {med:.1f} Hz"


def run_chords(song: Song, device: str) -> str:
    # The package decodes with ffmpeg; we pass soundfile-loaded audio to its internals instead.
    from chord_recognition import Vocabulary, _vocab_path
    from chord_recognition.decoder import build_vocabulary, decode_chords
    from chord_recognition.features import HOP_LENGTH, SR, compute_cqt
    from chord_recognition.model import load_ensemble, run_ensemble

    cqt = compute_cqt(song.mono(SR).astype(np.float32))
    models = load_ensemble(device=device)
    probs = run_ensemble(models, cqt, device=device)
    del models
    vocab = build_vocabulary(_vocab_path(Vocabulary.NORMAL))
    spans = decode_chords(vocab, probs, hop_length=HOP_LENGTH, sr=SR)
    labels = [s.chord for s in spans if s.chord != "N"]
    top = ", ".join(labels[:6])
    return f"{len(spans)} spans ({len(set(labels))} distinct): {top}"


def run_basic_pitch(song: Song, stems: dict[str, Any], scratch: Path) -> str:
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    if "bass" in stems:
        y, sr = stems["bass"]
        path = scratch / f"{song.id}_bass.wav"
        sf.write(str(path), y, sr)
        src = "bass stem"
    else:
        path, src = song.path, "mix"
    _, _midi, notes = predict(str(path), ICASSP_2022_MODEL_PATH)
    pitches = [n[2] for n in notes]
    rng = f"MIDI {min(pitches)}-{max(pitches)}" if pitches else "no notes"
    return f"{src}: {len(notes)} notes, {rng} (onnx, CPU)"


# ---- report -----------------------------------------------------------------------------------


def git_sha() -> str:
    try:
        return (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT)
            .decode()
            .strip()
        )
    except Exception:
        return "unknown"


def env_lines() -> list[str]:
    import importlib.metadata as md

    def v(pkg: str) -> str:
        try:
            return md.version(pkg)
        except md.PackageNotFoundError:
            return "-"

    gpu = "none"
    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        gpu = f"{p.name}, {p.total_memory / 2**30:.1f} GiB"
    return [
        f"- Date: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC · git `{git_sha()}`",
        f"- OS: {platform.platform()} · Python {platform.python_version()}",
        f"- GPU: {gpu} · torch {torch.__version__} · CUDA {torch.version.cuda}",
        f"- demucs {v('demucs')} (htdemucs_6s, segment {DEMUCS_SEGMENT_S}s, shifts 0) · "
        f"beat-this {v('beat-this')} (final0, dbn=False) · RMVPE rmvpe.pt (vendored) · "
        f"chord-recognition {v('chord-recognition')} (normal vocab) · "
        f"basic-pitch {v('basic-pitch')} (ONNX) · onnxruntime {v('onnxruntime')}",
    ]


def write_report(out: Path, songs: list[Song], rows: list[Row], errors: list[str]) -> str:
    lines = ["# Stage 1 · model smoke test", "", *env_lines(), "", "## Songs", ""]
    lines += [f"- `{s.id}`: {s.duration_s:.1f} s, {s.sr} Hz" for s in songs]
    lines += [
        "",
        "## Results",
        "",
        "Peak VRAM = `torch.cuda.max_memory_allocated` during that step (ONNX/CPU steps show 0).",
        "",
        "| Song | Model | Seconds | Peak VRAM (MB) | Output |",
        "|---|---|---:|---:|---|",
    ]
    lines += [
        f"| {r.song} | {r.model} | {r.seconds:.1f} | {r.peak_mb:.0f} | {r.result} |" for r in rows
    ]
    if errors:
        lines += ["", "## Errors", "", *[f"- {e}" for e in errors]]
    text = "\n".join(lines) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("songs", nargs="*")
    ap.add_argument("--out", type=Path, default=ROOT / "results/01-setup/smoke.md")
    ap.add_argument("--trim", type=float, default=None, help="only the first N seconds")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = ap.parse_args()

    songs = pick_songs(args.songs, args.trim)
    scratch = data_dir() / "cache" / "smoke"
    scratch.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []
    errors: list[str] = []
    dev = args.device

    for song in songs:
        print(f"== {song.id} ({song.duration_s:.1f} s)")
        stems: dict[str, Any] = {}
        steps: list[tuple[str, Callable[[], str]]] = [
            ("Demucs htdemucs_6s", partial(run_demucs, song, dev, stems)),
            ("Beat This! final0", partial(run_beat_this, song, dev)),
            ("RMVPE", partial(run_rmvpe, song, dev, stems)),
            ("Chord recogniser", partial(run_chords, song, dev)),
            ("Basic Pitch", partial(run_basic_pitch, song, stems, scratch)),
        ]
        for name, fn in steps:
            try:
                secs, peak, result = measure(fn)
                rows.append(Row(song.id, name, secs, peak, result))
                print(f"  {name:20s} {secs:7.1f} s  {peak:7.0f} MB  {result}")
            except Exception as e:
                free_gpu()
                errors.append(f"{song.id} / {name}: {type(e).__name__}: {e}")
                print(f"  {name:20s} FAILED: {type(e).__name__}: {e}")

    write_report(args.out, songs, rows, errors)
    print(f"wrote {args.out}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
