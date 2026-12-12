# Stage 1 · Setup — summary

- Branch `chore/setup` · base `850415f` · run on 12 Dec 2026, native Windows 11 (not WSL; see DECISIONS.md)
- Machine: RTX 3050 Laptop **6 GB** (driver 610.91) · Python 3.11.9 via uv · torch 2.5.1+cu124

## What was run

| Command | Result |
|---|---|
| `uv run pytest` (CPU, as CI) | 44 passed, 2 deselected (gpu/slow) |
| `uv run --extra models pytest -m "gpu or slow"` | 2 passed: RMVPE tracks a 220 Hz sine within 20 cents; Beat This! (`dbn=False`) finds ~96 bpm on the synthetic clip |
| `ruff check`, `ruff format --check`, `mypy` | clean |
| `python scripts/fetch_weights.py` | rmvpe.pt SHA-256 verified; Demucs htdemucs_6s and Beat This! final0 cached |
| `python scripts/smoke_models.py` | all 5 models ran: [smoke.md](smoke.md) |

## Key numbers (30 s synthetic clip, GPU)

| Model | Seconds | Peak VRAM (MB) | Sanity check |
|---|---:|---:|---|
| Demucs htdemucs_6s (segment 7.8 s) | 6.9 | 619 | energy in bass/other, vocals ≈ 0 (no vocals in the clip): correct |
| Beat This! final0 | 1.5 | 168 | 96.8 bpm vs 96 true |
| RMVPE (on the "other" stem) | 5.8 | 538 | voiced 92 %, median 565 Hz; melody range 392–740 Hz |
| Chord recogniser | 30.4 | 79 | D, A, Bm, G exactly as synthesised |
| Basic Pitch (ONNX, CPU) | 2.0 | ~0 | bass stem MIDI 31–45; true roots 31–38 (a few octave-up notes) |

The first run included weight loading from cold cache (Demucs 12.6 s). VRAM headroom is large: the 6 GB plan applies, and even 4 GB settings would fit.

## What looked wrong / to watch

- **Only the synthetic clip was used.** `data/songs/` does not exist yet, so the "3 songs" requirement is not met. Rerun `make smoke` (or `uv run --extra models python scripts/smoke_models.py`) when songs are in.
- Chord recogniser is the slowest step (30 s for 30 s of audio): `librosa.hybrid_cqt` on CPU dominates. Watch it on 4-minute songs in stage 2; cache its output.
- The chord package decodes audio with ffmpeg, which is not installed. The smoke script passes soundfile-loaded audio to its internals instead; stage 2 should do the same (or install ffmpeg).
- Basic Pitch needed `setuptools<81` (resampy imports `pkg_resources`); it logs harmless CoreML/TFLite/TF warnings.
- RMVPE on an instrumental falls back to the "other" stem (vocals RMS < 0.01); stage 2's `source_by_section` should do this per section.

## Next steps

Golden clip (self-recorded), 20-song manifest, rerun the smoke on 3 real songs, WSL2 before stage 9.
