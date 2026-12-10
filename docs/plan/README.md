# TarTal planning package

TarTal (called **FretFit** in `FretFit_Project_Brief.md`) turns any song, including Indian film and classical music, into guitar tabs fitted to the player's hand span, guitar scale length and level (1 to 5).

The brief is the source of truth for scope, models, licences and the 15-day plan. These files turn it into work you can hand to Claude Code, one branch and one session per stage.

## Files

| File | What it is for |
|---|---|
| [00-brainstorm-and-plan.md](00-brainstorm-and-plan.md) | Brainstorm, architecture, repo layout, critical path, schedule changes I recommend |
| [01-interfaces.md](01-interfaces.md) | The contracts every stage codes against: lead-sheet JSON, hand profile, tab IR, alphaTex mapping, LM tokens, HTTP API, cache keys |
| [02-risks-and-licences.md](02-risks-and-licences.md) | Licence register (what may ship in production), schedule risks, cut order, decision points |
| [stages/](stages/) | One spec per day: goal, inputs/outputs, files, steps, tests, licence notes, risks, cuts, and a kickoff prompt |
| [../../CLAUDE.md](../../CLAUDE.md) | Short repo memory for Claude Code: commands, conventions, gotchas |

## How to run a stage in Claude Code

1. `git switch main && git pull && git switch -c <branch from the stage spec>`
2. `claude -n <stage-name>` and switch to plan mode (Shift+Tab twice).
3. Paste the stage's **Kickoff prompt**. It tells Claude to read this file, `01-interfaces.md` and the stage spec.
4. Review the plan. Push back on anything that changes an interface in `01-interfaces.md` without updating that file in the same branch.
5. Let it build. Done means every box in **Done when** is ticked and `make test` passes.
6. Merge to `main` only when tests pass. `/clear` before unrelated work.

If a stage changes a contract, update `01-interfaces.md` in that same branch, so the next session sees the new contract.

## Stage list

| Day | Stage spec | Branch | Milestone |
|---|---|---|---|
| 1 | [01-setup.md](stages/01-setup.md) | `chore/setup` | |
| 2 | [02-listen-pipeline.md](stages/02-listen-pipeline.md) | `feat/listen-pipeline` | |
| 3 | [03-hand-model.md](stages/03-hand-model.md) | `feat/hand-model` | |
| 4 | [04-arranger-v1.md](stages/04-arranger-v1.md) | `feat/arranger-v1` | |
| 5 | [05-levels-capo.md](stages/05-levels-capo.md) | `feat/levels-capo` | Playable level-1 tab of a real song |
| 6 | [06-indian-music.md](stages/06-indian-music.md) | `feat/indian-music` | |
| 7 | [07-tab-lm-and-metrics.md](stages/07-tab-lm-and-metrics.md) | `feat/tab-lm`, `feat/eval-metrics` | |
| 8 | [08-rerank-baselines.md](stages/08-rerank-baselines.md) | `feat/rerank-baselines` | |
| 9 | [09-backend.md](stages/09-backend.md) | `feat/backend-api` | |
| 10 | [10-frontend.md](stages/10-frontend.md) | `feat/frontend` | |
| 11 | [11-agent-deploy.md](stages/11-agent-deploy.md) | `feat/agent`, `chore/deploy` | Demo site live |
| 12 | [12-benchmark.md](stages/12-benchmark.md) | `exp/benchmark` | |
| 13 | [13-pilot-study.md](stages/13-pilot-study.md) | `exp/pilot-study` | |
| 14 | [14-paper.md](stages/14-paper.md) | `docs/paper` | |
| 15 | [15-ship.md](stages/15-ship.md) | `release/v0.1` | arXiv preprint |
