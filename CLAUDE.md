# TarTal

Any song (incl. Indian film/classical) → guitar tabs fitted to the player's hand span (mm), scale length and level 1–5.
Scope, models, licences and the 15-day plan: `FretFit_Project_Brief.md` (FretFit = old name). Specs: `docs/plan/`.
Contracts: `docs/plan/01-interfaces.md`. If you change a contract, update that file in the same branch.

## Stage workflow (always)
- One stage = one NEW session: `claude -n <stage-name>`, then `/start-task <stage>` (syncs main, creates the branch, loads the spec, proposes a plan and waits).
- Build only after the plan is approved. Finish with `/finish-task` (tests, safety checks, commit, push the branch). **Never merge and never push to main**: the owner merges on GitHub.
- Commands live in `.claude/commands/` (`/start-task`, `/finish-task`, `/status`). Stage → branch table: `.claude/commands/start-task.md`.
- **Progress memory:** read `docs/progress/CONTEXT.md` first (current state); `TASKS.md` tracker, `DONE.md` in-depth log, `DECISIONS.md`, `BLOCKERS.md`. `/finish-task` must update them and write `results/<stage>/summary.md`.
- Results: small committed files in `results/<stage>/` (rules in `results/README.md`); raw/big outputs in `data/results/`.

## Commands
- `make setup` – uv sync + pre-commit · `make test` – pytest (CPU, skips `gpu`/`slow`) · `make lint` – ruff + mypy
- `make smoke` – run all pretrained models on 3 songs (GPU) · `make paper` – build PDF
- `tartal listen <audio>` → lead sheet · `tartal arrange <leadsheet> --level 1 --span 100 --scale 648` → tab JSON
- `tartal render <tab> --html out.html` · `tartal eval <dir>` · `tartal bench configs/benchmark.yaml`
- `docker compose -f docker/compose.yaml up` · web: `cd web && pnpm dev`

## Conventions
- Python 3.11, uv, src layout `src/tartal/`, pydantic v2 models in `schema/`, Typer CLI, pytest, ruff.
- Strings 1 = high E … 6 = low E (alphaTex order). Tab frets are relative to capo; **mm maths uses abs fret = capo + fret**.
- Time: seconds for audio, 16th-note slots for the grid. Pitch: MIDI + cents. Lengths: mm.
- Arranger is deterministic (seeded). Hand model and arranger are pure functions, no I/O.
- Level behaviour lives in `configs/levels.yaml`, not in code branches.

## Gotchas
- **Never** install or import madmom (Beat This! must use `dbn=False`), MuScriptor, or ship Saraga data. CI guard enforces it.
- Never commit audio, weights, DadaGP/Saraga files, study responses or full tabs of copyrighted songs. `data/` is gitignored.
- GPU is an RTX 3050 laptop (4 GB unless noted): one model at a time, free memory between steps (`listen/gpu.py`), Demucs with small `segment`.
- Load audio with soundfile/ffmpeg, not `torchaudio.load` (version breakage with Demucs).
- Develop in WSL2; RQ needs fork, so the worker never runs on native Windows.
- alphaTex syntax changed in alphaTab 1.7: check the pinned version's docs before editing `render/alphatex.py`.
- alphaTab in Next.js: client-only import, fonts/soundfont served from `web/public/alphatab/`.
- `TARTAL_USE_LM=false` in production until DadaGP terms allow commercial use.
- The agent LLM only chooses parameters; it never writes notes or frets.
