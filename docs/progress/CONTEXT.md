# TarTal — current context

> Read by `/start-task` before every stage. Rewritten (not appended) by `/finish-task` so it always describes the system **as it is now**. Keep it under ~150 lines; history belongs in DONE.md.

_Last updated: 12 Dec 2026, after stage 1 (setup, pushed as wip) · by: `claude -n setup`_

## Where we are
- Stage 1 (setup) built and pushed as **wip** on `chore/setup`: the code is done; owner tasks remain (songs, golden clip, emails). Next: **Stage 2 · Listen pipeline** (`/start-task 2`) once stage 1 is merged.
- Main contains (after merge): uv project, schema models, CLI skeleton, CI, smoke script, vendored RMVPE, notices.

## Environment
- GPU: RTX 3050 Laptop **6 GB** (driver 610.91) → 6 GB settings (Demucs segment 7.8 s). Smoke peak 619 MB.
- OS: **native Windows 11**, repo at `D:\12345\TarTal`. No WSL Ubuntu yet; needed before stage 9 (RQ needs fork).
- Python 3.11.9 (uv-managed `.venv`), torch 2.5.1+cu124, CUDA 12.4.
- `make` is not installed: use `mingw32-make <target>` or the `uv` commands directly.
- ffmpeg **not installed** (soundfile reads wav/flac/mp3; m4a needs ffmpeg).
- Weights: `~/.cache/tartal/weights/rmvpe.pt` (SHA-256 pinned in `scripts/fetch_weights.py`); Demucs and Beat This! in `~/.cache/torch/hub/checkpoints/`; Basic Pitch and chord weights ship inside their packages. Override with `TARTAL_CACHE_DIR`.

## Module map (what exists and its entry point)
| Module | Status | Entry point | Notes |
|---|---|---|---|
| `schema/` | **done** (v1.0) | `LeadSheet`, `HandProfile`, `ArrangeRequest`, `TabIR` | `extra="forbid"`; validators listed below |
| `listen/` | stubs + `synth.py` + `_rmvpe/` | `RMVPE(weights, device).f0(audio_16k)` → Hz per 10 ms; `synthetic_song()` | RMVPE needs the `models` extra |
| `config.py` / `paths.py` | done | `load_config(name)`, `scale_length_mm(guitar)`; `cache_dir()`, `weights_dir()`, `data_dir()` | |
| `hand/` | not started | | |
| `arrange/` | not started | `arrange(ls, profile, level, options) -> TabIR` | |
| `indian/` | not started | | |
| `render/` | not started | `render_alphatex(tab)` | |
| `lm/` | not started | `LMScorer.score(tokens)` | optional |
| `eval/` | not started | `tartal eval`, `tartal bench` | |
| `api/` | not started | FastAPI app | |
| `agent/` | not started | | |
| `web/` | not started | Next.js | |
| `cli.py` | skeleton | `tartal --version`; `listen/arrange/render/eval/bench` are stubs that exit 1 naming their stage | |

## How to run (only commands that work today)
- `uv sync` (core + dev, as CI) · `uv sync --extra models` (GPU stack)
- `uv run pytest` → 44 CPU tests · `uv run --extra models pytest -m "gpu or slow"` → 2 GPU tests
- `uv run ruff check . && uv run ruff format --check . && uv run mypy`
- `uv run --extra models python scripts/fetch_weights.py`
- `uv run --extra models python scripts/smoke_models.py [songs...] [--trim 60]` → `results/01-setup/smoke.md`
- `uv run tartal --version`

## Interfaces in force
- `docs/plan/01-interfaces.md` v1.0, plus the stage-1 clarifications in §4: `event.slot` is **absolute** (from the first downbeat); `role ∈ {melody, bass, harmony, drone}`; `barre` = barre fret or null; one note per string per event; `midi == tuning[string-1] + capo + fret`; the melody is sorted and monophonic (1 ms tolerance); unknown keys are rejected.
- Example JSON for every contract: `tests/fixtures/schema/*.example.json` (round-trip tested).

## Config and weights that matter
- `configs/guitars.yaml`: scale lengths (classical 650, acoustic 645, Gibson 628, Fender 648, 3/4 580).
- `configs/levels.yaml`: empty placeholder (stages 3/5 fill it).
- `pyproject.toml` `[tool.uv]`: TensorFlow overridden away (basic-pitch); torch from the cu124 index; chord-recognition pinned to codeberg `00825ad`; `setuptools<81` for resampy.

## Known gotchas (learned the hard way)
- basic-pitch 0.4.0 hard-requires TensorFlow on py3.11 → uv `override-dependencies`; import `ICASSP_2022_MODEL_PATH` (picks ONNX). Harmless CoreML/TFLite/TF warnings.
- resampy imports `pkg_resources` → keep `setuptools<81`.
- `chord_recognition.recognize()` decodes with **ffmpeg**; call `features.compute_cqt` + `model.load_ensemble/run_ensemble` + `decoder.decode_chords` on soundfile audio at 22050 Hz instead (see `scripts/smoke_models.py::run_chords`). It is slow (~1× real time, CPU CQT): cache it.
- `rmvpe.pt` (RVC distribution) = 128 mels, n_fft 1024, hop 160, fmin 30, fmax 8000, no TimbreFilter; the vendored code loads it `strict=True`.
- Beat This!: call `Audio2Beats(..., dbn=False)(signal, sr)` with our own audio; its file loader can fall back to madmom.
- Demucs: normalise by the mix's mean/std, `apply_model(..., segment=7.8, shifts=0, split=True)`; pass tensors, never `torchaudio.load`.
- On an instrumental the vocals stem is near-silent: fall back to "other" (RMS < 0.01).

## Notes for the next stage
- Stage 2 can lift the model calls from `scripts/smoke_models.py` into `listen/separate.py`, `beats.py`, `melody.py`, `chords.py`, `bass.py`, and add `listen/gpu.py` (free memory between steps).
- Golden clip: until the owner commits `tests/fixtures/golden.wav`, golden tests can use `listen.synth.synthetic_song()` (deterministic, known chords D–A–Bm–G at 96 bpm).
- Install ffmpeg first if songs are m4a.
- Rerun the smoke on 3 real songs once `data/songs/manifest.csv` exists (column `source` = file name inside `data/songs/`).
