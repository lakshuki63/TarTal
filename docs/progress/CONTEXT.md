# TarTal — current context

> Read by `/start-task` before every stage. Rewritten (not appended) by `/finish-task` so it always describes the system **as it is now**. Keep it under ~150 lines; history belongs in DONE.md.

_Last updated: 10 Dec 2026, after planning (no code yet) · by: planning thread_

## Where we are
- Stages done: none. Next: **Stage 1 · Setup** (`/start-task 1`).
- Main branch contains: brief, build guide PDF, `docs/plan/`, `docs/progress/`, `results/README.md`, CLAUDE.md, slash commands.

## Environment (fill in on day 1)
- GPU / VRAM: _unknown (run `nvidia-smi`)_
- OS / where the repo lives: Windows, `D:\12345\TarTal`; plan recommends a WSL2 clone in `~/tartal`
- Python / torch / CUDA versions: _tbd_
- Model weights location: _tbd_ (`~/.cache/tartal/`)

## Module map (what exists and its entry point)
| Module | Status | Entry point | Notes |
|---|---|---|---|
| `schema/` | not started | | contracts in `docs/plan/01-interfaces.md` |
| `listen/` | not started | `listen(path) -> LeadSheet` | |
| `hand/` | not started | | |
| `arrange/` | not started | `arrange(ls, profile, level, options) -> TabIR` | |
| `indian/` | not started | | |
| `render/` | not started | `render_alphatex(tab)` | |
| `lm/` | not started | `LMScorer.score(tokens)` | optional |
| `eval/` | not started | `tartal eval`, `tartal bench` | |
| `api/` | not started | FastAPI app | |
| `agent/` | not started | | |
| `web/` | not started | Next.js | |

## How to run (only commands that work today)
- _none yet_

## Interfaces in force
- As specified in `docs/plan/01-interfaces.md` v1.0. List any deviations here with the stage that made them.

## Config and weights that matter
- _none yet_

## Known gotchas (learned the hard way)
- _none yet; see CLAUDE.md for planned ones_

## Notes for the next stage
- Stage 1: send the outside-world emails the same day (see TASKS.md); write the golden clip early; record VRAM above.
