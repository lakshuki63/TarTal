# TarTal

Any song, including Indian film and classical music, turned into guitar tabs that fit **your** hand: hand span in millimetres, your guitar's scale length, and a level from 1 (beginner) to 5.

> Status: stage 1 (setup).

## How it works

```
audio ─► Listen (GPU, once per song) ─► lead sheet JSON ─► Arrange (CPU, < 2 s) ─► tab JSON ─► alphaTex viewer
                                                            ▲
                                       hand span (mm) + scale length + level
```

Contracts between the blocks are the pydantic models in [`src/tartal/schema/`](src/tartal/schema/); example JSON in [`tests/fixtures/schema/`](tests/fixtures/schema/).

## Setup

Needs [uv](https://docs.astral.sh/uv/). uv installs Python 3.11 itself.

```bash
uv sync                      # core + dev (what CI uses)
uv run pre-commit install
uv sync --extra models       # GPU models: torch 2.5.1 (CUDA 12.4), Demucs, Beat This!, Basic Pitch (ONNX), chords
uv run --extra models python scripts/fetch_weights.py   # RMVPE weights (+ warms Demucs / Beat This! caches)
```

The `Makefile` wraps these (`make setup`, `make setup-models`, `make weights`). On native Windows use `mingw32-make` or run the `uv` commands directly. The plan's target environment is WSL2 Ubuntu; the API worker (stage 9) must run on Linux.

## Commands

| Command | What it does |
|---|---|
| `make test` | CPU tests (skips `gpu` / `slow`) |
| `make lint` | ruff + mypy |
| `make smoke` | runs the 5 pretrained models on 3 songs, writes `results/01-setup/smoke.md` |
| `uv run --extra models tartal listen song.mp3 [--force step] [--out ls.json]` | audio → lead sheet JSON in `data/cache/{sha}/leadsheet@1.0.json`; every step cached by audio hash (a repeat run takes well under 2 s) |
| `uv run --extra models python scripts/listen_timings.py` | per-step listen timings on 3 manifest songs → `results/02-listen-pipeline/timings.md` |
| `uv run tartal arrange ls.json --level 3 --span 100 --scale 648 [--capo 0] [--texture melody] [--out tab.json]` | lead sheet → tab JSON (melody + bass, fitted to the hand span in mm; capo search arrives in stage 5) |
| `uv run tartal render tab.json [--alphatex tab.alphatex] [--html tab.html]` | tab → alphaTex (alphaTab 1.9.0) and/or a self-contained viewer page with playback (opens in any browser; needs internet for the alphaTab CDN) |
| `uv run python scripts/arrange_timings.py` | arranges the cached lead sheets at levels 1/3/5 → `results/04-arranger-v1/timings.md`, viewer pages in `data/results/04-arranger-v1/` |
| `node scripts/check_alphatex.mjs <alphaTab.mjs> file.alphatex` | parses alphaTex with alphaTab's own importer and reports errors (instructions at the top of the script) |
| `tartal --version` | CLI; `eval`, `bench` arrive in later stages |

Test songs go in `data/songs/` (gitignored) with `data/songs/manifest.csv`:

```
id,title,artist,language,category,source,duration_s,notes
IN-01,...,...,hi,film,in01.mp3,212,
```

`source` is the file name inside `data/songs/`. Only audio you own; never commit audio.

## Licences

Code: MIT ([LICENSE](LICENSE)). Models and libraries: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). madmom and MuScriptor are never installed (a test enforces it).
