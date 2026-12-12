# Third-party notices

TarTal's own code is MIT ([LICENSE](LICENSE)). It uses the components below. The "Prod" column is from the licence register in [`docs/plan/02-risks-and-licences.md`](docs/plan/02-risks-and-licences.md): whether the component may go into the production image. Re-check this file whenever `uv.lock` changes. Not legal advice.

Versions are the ones in `uv.lock` as of stage 1 (12 Dec 2026).

## Pretrained models

| Component | Version / weights | Source | Licence | Prod | Notes |
|---|---|---|---|---|---|
| Demucs (`htdemucs_6s`) | `demucs==4.0.1` | https://github.com/facebookresearch/demucs | MIT (code and weights) | Yes | Weights fetched by Demucs via torch.hub into its own cache. Audio is passed as tensors; we never call `torchaudio.load`. |
| Beat This! (`final0`) | `beat-this==1.1.0` | https://github.com/CPJKU/beat_this | MIT (code and weights) | Yes | Always `dbn=False`, so madmom is never needed. Checkpoint fetched via torch.hub. |
| RMVPE | code vendored from commit `a6db1cd` into `src/tartal/listen/_rmvpe/`; weights `rmvpe.pt`, SHA-256 `6d62215f4306e3ca278246188607209f09af3dc77ed4232efdd069798c4ec193` | code: https://github.com/Dream-High/RMVPE · weights: https://huggingface.co/lj1995/VoiceConversionWebUI (RVC project) | code: Apache-2.0 (full text in `src/tartal/listen/_rmvpe/LICENSE`); weights: MIT (RVC project distribution) | Yes, with this notice | Modified for inference only (see header of `rmvpe.py`). Weights downloaded by `scripts/fetch_weights.py` into `~/.cache/tartal/weights/`, never committed. |
| Chord recogniser | `chord-recognition` 1.0.0 at codeberg commit `00825ad` | https://codeberg.org/zopieux/chord_recognition (port of https://github.com/music-x-lab/ISMIR2019-Large-Vocabulary-Chord-Recognition) | MIT (port's LICENSE: "Copyright (c) 2023 Music X Lab") | **Not until confirmed** | The 5 ensemble weight files ship inside the package. The licence of those weights is not stated separately: confirm that the original repo's MIT licence covers them before the production image (BLOCKERS.md). |
| Basic Pitch | `basic-pitch==0.4.0`, bundled ICASSP 2022 ONNX model | https://github.com/spotify/basic-pitch | Apache-2.0 | Yes | ONNX backend via `onnxruntime`; TensorFlow is excluded with a uv override. |

## Python libraries (direct dependencies)

| Package | Licence | Prod |
|---|---|---|
| pydantic | MIT | Yes |
| typer, rich | MIT | Yes |
| PyYAML | MIT | Yes |
| numpy, scipy | BSD-3-Clause | Yes |
| soundfile (bundles libsndfile, LGPL-2.1, dynamically loaded) | BSD-3-Clause | Yes |
| librosa | ISC | Yes |
| numba | BSD-2-Clause | Yes |
| mir_eval | MIT | Yes |
| pretty_midi | MIT | Yes |
| torch, torchaudio (`2.5.1+cu124`) | BSD-3-Clause (CUDA runtime under NVIDIA EULA) | Yes |
| einops | MIT | Yes |
| rotary-embedding-torch | MIT | Yes |
| soxr (python-soxr; libsoxr LGPL-2.1) | LGPL-2.1+ | Yes, as a dynamically linked library |
| onnxruntime | MIT | Yes |
| tqdm | MIT / MPL-2.0 | Yes |
| pytest, hypothesis, ruff, mypy, pre-commit (dev only) | MIT / MPL-2.0 | No (dev only) |

## External programs

| Program | Licence | Use |
|---|---|---|
| ffmpeg | LGPL/GPL depending on build | Decoding (stage 2+), called as a separate binary, never linked. |

## Never used in this project

madmom (its pretrained models are CC BY-NC-SA), MuScriptor weights (CC BY-NC) and Saraga data (CC BY-NC-SA) are **not** dependencies. `tests/unit/test_licence_guard.py` fails if madmom or MuScriptor can be imported or appear in `pyproject.toml` / `uv.lock`, or if Saraga/DadaGP files appear outside `data/`.

## Planned (added when their stage lands)

alphaTab (MPL-2.0, stage 4/10), FluidSynth + soundfont (stage 12, research only), DadaGP-trained tab LM (stage 7b, research only until the commercial-use question is answered; `TARTAL_USE_LM=false` in production), hosted LLM (stage 11, provider terms).
