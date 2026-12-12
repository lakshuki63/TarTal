# TarTal — done log

> One entry per finished (or pushed-as-wip) stage, appended by `/finish-task`. In depth: a reviewer, your future self and the paper should be able to understand what was built and why without reading the code. Newest at the bottom.

## Entry template

```
## Stage <n> · <title> — <done | wip>
- Date: <YYYY-MM-DD> · Branch: `<branch>` · Commit: `<sha>` · PR: <link or "not opened yet">
- Session: `claude -n <name>`

### What was built
<3–10 sentences: the approach, the main functions/classes, how it fits the pipeline>

### Files
- Added: …
- Changed: …

### Interfaces
<new or changed contracts; "none" if unchanged; confirm 01-interfaces.md updated>

### Tests and checks
- `make test`: <passed/failed counts> · lint: <ok>
- Done-when: <x/y> — list any item not done and why

### Results
<key numbers; link to results/<stage>/summary.md and figures>

### Deviations from the spec
<what differs from docs/plan/stages/<file> and why>

### Decisions and open issues
<link to DECISIONS.md / BLOCKERS.md entries>

### Time spent
<rough hours; where the time went>
```

---

## Stage 1 · Setup — wip
- Date: 2026-12-12 · Branch: `chore/setup` · Commit: see `git log chore/setup` · PR: not opened yet
- Session: `claude -n setup`

### What was built
A Python 3.11 project managed by uv with a src layout (`src/tartal/`), split into a light core (pydantic, typer, numpy, librosa, soundfile…) that CI installs and a `models` extra holding the GPU stack (torch 2.5.1+cu124, Demucs 4.0.1, Beat This! 1.1.0, Basic Pitch 0.4.0 via ONNX, chord recogniser pinned to a codeberg commit). All contracts in `01-interfaces.md` are pydantic v2 models (`schema/leadsheet.py`, `profile.py`, `tab.py`) that reject unknown keys and enforce the conventions: strings 1–6, frets 0–24, capo 0–7, level 1–5, cents ±50, a monophonic sorted melody, one note per string per event, and `midi == tuning[string-1] + capo + fret`. The minimal RMVPE inference code is vendored under `listen/_rmvpe/` with its Apache-2.0 licence; the mel count became a parameter because the common `rmvpe.pt` checkpoint uses 128 mels, and loading is `strict=True`, so a mismatch fails loudly. `scripts/fetch_weights.py` downloads rmvpe.pt with a pinned SHA-256 and warms the Demucs/Beat This! caches. `scripts/smoke_models.py` runs the 5 models one at a time on up to 3 songs (manifest) or a deterministic synthetic clip (`listen/synth.py`), recording seconds and peak VRAM into `results/01-setup/smoke.md`. The `tartal` CLI has `--version`; later commands are stubs that name their stage.

### Files
- Added: `pyproject.toml`, `uv.lock`, `.python-version`, `Makefile`, `.gitignore`, `.env.example`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `.github/pull_request_template.md`, `LICENSE` (MIT), `THIRD_PARTY_NOTICES.md`, `src/tartal/{__init__,cli,config,paths}.py`, `src/tartal/schema/*`, `src/tartal/listen/{synth.py,_rmvpe/}`, subpackage stubs for indian/hand/arrange/render/lm/eval/api/agent, `configs/{guitars,levels}.yaml`, `scripts/{fetch_weights,smoke_models}.py`, `tests/conftest.py`, `tests/unit/test_{schema,cli_config,licence_guard,synth,models_gpu}.py`, `tests/fixtures/schema/*.example.json`, `results/01-setup/{summary,smoke}.md`
- Changed: `README.md`, `docs/plan/01-interfaces.md` (clarifications), `docs/progress/*`

### Interfaces
No breaking change; `schema_version` stays 1.0. `01-interfaces.md` §4 gained clarifications: `event.slot` is absolute (from the first downbeat), `role ∈ {melody, bass, harmony, drone}`, `barre` = barre fret or null, and the validation rules listed above.

### Tests and checks
- `uv run pytest`: 44 passed, 2 deselected · GPU tests: 2 passed · ruff, ruff format, mypy: clean
- Done-when: 0/5 fully, 3/5 partly — WSL not installed (built on native Windows by owner's choice); CI not yet run (runs on push); smoke on the synthetic clip only (no songs yet); golden clip, manifest, emails and recruitment are owner tasks.

### Results
All 5 models run on the 6 GB GPU; peak VRAM 619 MB (Demucs). Chords on the synthetic clip came out exactly D–A–Bm–G; Beat This! 96.8 vs 96 bpm. See [results/01-setup/summary.md](../../results/01-setup/summary.md).

### Deviations from the spec
- Native Windows instead of WSL2 (owner's decision; WSL needed before stage 9 for RQ).
- `make` is not installed; the Makefile uses only `uv` commands and runs under `mingw32-make`.
- No `notebooks/01_models_smoke.ipynb`; the spec allows `scripts/smoke_models.py` instead.
- `tests/fixtures/golden.wav` not committed: it must be the owner's own recording. The synthetic clip is generated, never committed.
- Basic Pitch needed a uv override to drop TensorFlow and `setuptools<81` for resampy.
- The chord recogniser's own loader needs ffmpeg; the smoke script feeds it soundfile audio instead.

### Decisions and open issues
DECISIONS.md: native Windows for now; 6 GB settings; MIT; TF override; torch 2.5.1/cu124; Demucs 4.0.1 kept although 4.1.0 exists. BLOCKERS.md: VRAM resolved; ffmpeg; songs; WSL.

### Time spent
About 2 hours, mostly dependency resolution (TensorFlow, pkg_resources, ffmpeg) and matching RMVPE weights to the vendored code.
