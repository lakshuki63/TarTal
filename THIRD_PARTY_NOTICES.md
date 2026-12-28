# Third-party notices

TarTal's own code is MIT ([LICENSE](LICENSE)). It uses the components below. The "Prod" column says whether the component may go into the production image. Re-check this file whenever `uv.lock` changes. Not legal advice.

Versions are the ones in `uv.lock` as of stage 1 (12 Dec 2026).

## Pretrained models

| Component | Version / weights | Source | Licence | Prod | Notes |
|---|---|---|---|---|---|
| Demucs (`htdemucs_6s`) | `demucs==4.0.1` | https://github.com/facebookresearch/demucs | MIT (code and weights) | Yes | Weights fetched by Demucs via torch.hub into its own cache. Audio is passed as tensors; we never call `torchaudio.load`. |
| Beat This! (`final0`) | `beat-this==1.1.0` | https://github.com/CPJKU/beat_this | MIT (code and weights) | Yes | Always `dbn=False`, so madmom is never needed. Checkpoint fetched via torch.hub. |
| RMVPE | code vendored from commit `a6db1cd` into `src/tartal/listen/_rmvpe/`; weights `rmvpe.pt`, SHA-256 `6d62215f4306e3ca278246188607209f09af3dc77ed4232efdd069798c4ec193` | code: https://github.com/Dream-High/RMVPE · weights: https://huggingface.co/lj1995/VoiceConversionWebUI (RVC project) | code: Apache-2.0 (full text in `src/tartal/listen/_rmvpe/LICENSE`); weights: MIT (RVC project distribution) | Yes, with this notice | Modified for inference only (see header of `rmvpe.py`). Weights downloaded by `scripts/fetch_weights.py` into `~/.cache/tartal/weights/`, never committed. |
| Chord recogniser | `chord-recognition` 1.0.0 at codeberg commit `00825ad` | https://codeberg.org/zopieux/chord_recognition (port of https://github.com/music-x-lab/ISMIR2019-Large-Vocabulary-Chord-Recognition) | MIT (port's LICENSE: "Copyright (c) 2023 Music X Lab") | Yes | The 5 ensemble weight files ship inside the package. The original repository, whose LICENSE is MIT, has the five ensemble weight files committed in it (`cache_data/*.sdict`, checked 24 Dec 2026), so its licence covers them; owner approved shipping them. |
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
| fastapi, huey, redis, pydantic-settings, anthropic | MIT | Yes |
| httpx2 | BSD-3-Clause | Yes |
| uvicorn | BSD-3-Clause | Yes |
| python-multipart | Apache-2.0 | Yes |
| structlog | MIT OR Apache-2.0 | Yes |
| pytest, hypothesis, ruff, mypy, pre-commit, httpx, fakeredis (dev only) | MIT / MPL-2.0 / BSD-3-Clause | No (dev only) |

## Packages in the production images

Every Python package that `uv.lock` can put into the API or worker image, including indirect ones (stage 9, 24 Dec 2026). Licences come from each package's metadata. `scripts/check_prod_licences.py` compares this table with `uv.lock` in the tests and with the installed packages inside the built images; it fails on a missing row or a licence that cannot ship.

| Package | Licence | Notes |
|---|---|---|
| annotated-doc | MIT |  |
| annotated-types | MIT |  |
| anthropic | MIT |  |
| anyio | MIT |  |
| async-timeout | Apache-2.0 |  |
| audioread | MIT |  |
| basic-pitch | Apache-2.0 | weights: see "Pretrained models" |
| beat-this | MIT | weights: see "Pretrained models" |
| certifi | MPL-2.0 | unmodified |
| cffi | MIT-0 |  |
| charset-normalizer | MIT |  |
| chord-recognition | MIT | weights: see "Pretrained models" |
| click | BSD-3-Clause |  |
| cloudpickle | BSD-3-Clause |  |
| colorama | BSD-3-Clause | Windows only |
| decorator | BSD-2-Clause |  |
| demucs | MIT | weights: see "Pretrained models" |
| docstring-parser | MIT |  |
| dora-search | MIT |  |
| einops | MIT |  |
| fastapi | MIT |  |
| filelock | MIT |  |
| flatbuffers | Apache-2.0 |  |
| fsspec | BSD-3-Clause |  |
| h11 | MIT |  |
| httpcore2 | BSD-3-Clause |  |
| httpx2 | BSD-3-Clause |  |
| huey | MIT |  |
| idna | BSD-3-Clause |  |
| importlib-resources | Apache-2.0 |  |
| jinja2 | BSD-3-Clause |  |
| jiter | MIT |  |
| joblib | BSD-3-Clause |  |
| julius | MIT |  |
| lameenc | LGPL-3.0-or-later | Demucs dependency (MP3 writer, never called by us); unmodified extension module |
| lazy-loader | BSD-3-Clause |  |
| librosa | ISC |  |
| llvmlite | BSD-2-Clause |  |
| markdown-it-py | MIT |  |
| markupsafe | BSD-3-Clause |  |
| mdurl | MIT |  |
| mido | MIT |  |
| mir-eval | MIT |  |
| mpmath | BSD-3-Clause |  |
| msgpack | Apache-2.0 |  |
| narwhals | MIT |  |
| networkx | BSD-3-Clause |  |
| numba | BSD-2-Clause |  |
| numpy | BSD-3-Clause |  |
| nvidia-cublas-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cuda-cupti-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cuda-nvrtc-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cuda-runtime-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cudnn-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cufft-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-curand-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cusolver-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-cusparse-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-nccl-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-nvjitlink-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| nvidia-nvtx-cu12 | NVIDIA CUDA Toolkit EULA (redistributable runtime) | GPU worker image only |
| omegaconf | BSD-3-Clause |  |
| onnxruntime | MIT |  |
| opentelemetry-api | Apache-2.0 |  |
| openunmix | MIT | code only; its `umxl` weights are non-commercial and never downloaded |
| packaging | Apache-2.0 OR BSD-2-Clause |  |
| platformdirs | MIT |  |
| pooch | BSD-3-Clause |  |
| pretty-midi | MIT |  |
| protobuf | BSD-3-Clause |  |
| pycparser | BSD-3-Clause |  |
| pydantic | MIT |  |
| pydantic-core | MIT |  |
| pydantic-settings | MIT |  |
| pygments | BSD-2-Clause |  |
| python-dotenv | BSD-3-Clause |  |
| python-multipart | Apache-2.0 |  |
| pyyaml | MIT |  |
| redis | MIT |  |
| requests | Apache-2.0 |  |
| resampy | ISC |  |
| retrying | Apache-2.0 |  |
| rich | MIT |  |
| rotary-embedding-torch | MIT |  |
| scikit-learn | BSD-3-Clause |  |
| scipy | BSD-3-Clause |  |
| setuptools | MIT |  |
| shellingham | ISC |  |
| six | MIT |  |
| sniffio | MIT OR Apache-2.0 |  |
| soundfile | BSD-3-Clause (bundles libsndfile, LGPL-2.1) |  |
| soxr | LGPL-2.1-or-later | unmodified, dynamically linked |
| starlette | BSD-3-Clause |  |
| structlog | MIT OR Apache-2.0 |  |
| submitit | MIT |  |
| sympy | BSD-3-Clause |  |
| threadpoolctl | BSD-3-Clause |  |
| torch | BSD-3-Clause |  |
| torchaudio | BSD-2-Clause |  |
| tqdm | MPL-2.0 AND MIT | unmodified |
| treetable | Unlicense |  |
| triton | MIT | GPU worker image only |
| truststore | MIT |  |
| typer | MIT |  |
| typing-extensions | PSF-2.0 |  |
| typing-inspection | MIT |  |
| urllib3 | MIT |  |
| uvicorn | BSD-3-Clause |  |

## External programs

| Program | Licence | Use |
|---|---|---|
| ffmpeg | LGPL/GPL depending on build | Decoding (stage 2+), called as a separate binary, never linked. In the images: the unmodified Debian package. |
| Redis 7 (`redis:7-alpine`) | RSALv2 / SSPLv1 from 7.4 on (source-available), BSD-3-Clause before | Job queue, run as a separate unmodified container for our own backend only; not offered as a service. |

## Browser (viewer, stage 4)

| Component | Version | Source | Licence | Prod | Notes |
|---|---|---|---|---|---|
| alphaTab (`@coderline/alphatab`) | 1.9.0 (pinned in `src/tartal/render/alphatex.py` and the viewer's CDN URL) | https://github.com/CoderLine/alphaTab, loaded unmodified from https://cdn.jsdelivr.net/npm/@coderline/alphatab@1.9.0/ | MPL-2.0 | Yes | Used unmodified. If we ever edit alphaTab's own files, those files must be published under MPL-2.0. `scripts/check_alphatex.mjs` loads a local copy of the npm package only to validate alphaTex; nothing of alphaTab is committed. |
| Bravura music font (ships with alphaTab) | as in alphaTab 1.9.0 | `dist/font/` of the alphaTab package | SIL OFL 1.1 | Yes | Loaded from the same CDN. |
| SONiVOX soundfont `sonivox.sf2` (ships with alphaTab) | as in alphaTab 1.9.0 | `dist/soundfont/` of the alphaTab package | Apache-2.0 (Sonic Network Inc., per the package's `dist/soundfont/LICENSE`) | Yes, with this notice | Playback only; loaded from the CDN. |

## Web app (`web/`, stage 10)

Direct dependencies that ship in the web image or run in the browser. Exact versions are in `web/pnpm-lock.yaml`; `pnpm licenses list --prod` lists the indirect ones (all permissive except sharp's libvips, below).

| Component | Licence | Prod | Notes |
|---|---|---|---|
| Next.js, React, React DOM | MIT | Yes |  |
| `@coderline/alphatab` 1.9.0 | MPL-2.0 | Yes | The same unmodified files as above, served from `public/alphatab/` instead of the CDN, with the Bravura font (OFL 1.1) and the SONiVOX soundfont (Apache-2.0) and their licence files. |
| Figtree font (`@fontsource-variable/figtree`) | SIL OFL 1.1 | Yes | Served from our own site. |
| sharp and libvips (`@img/sharp-*`) | Apache-2.0; libvips LGPL-3.0-or-later | Yes, unmodified | An optional part of Next.js, dynamically loaded. Not used: image optimisation is switched off. |
| caniuse-lite | CC-BY-4.0 | Build only | Browser data from caniuse.com. |
| Tailwind CSS, TypeScript, ESLint, Prettier, Vitest, Playwright | MIT / Apache-2.0 | No (build and tests) |  |

## Never used in this project

madmom (its pretrained models are CC BY-NC-SA), MuScriptor weights (CC BY-NC) and Saraga data (CC BY-NC-SA) are **not** dependencies. `tests/unit/test_licence_guard.py` fails if madmom or MuScriptor can be imported or appear in `pyproject.toml` / `uv.lock`, or if Saraga/DadaGP files appear outside `data/`.

## Planned (added when their stage lands)

FluidSynth + soundfont (stage 12, research only), DadaGP-trained tab LM (stage 7b, research only until the commercial-use question is answered; `TARTAL_USE_LM=false` in production), hosted LLM (stage 11, provider terms).
