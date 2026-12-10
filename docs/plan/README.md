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
| [../../.claude/commands/](../../.claude/commands/) | `/start-task <stage>`, `/finish-task`, `/status` slash commands |
| [../progress/](../progress/README.md) | Project memory: CONTEXT (current state), TASKS (tracker), DONE (in-depth log), DECISIONS, BLOCKERS |
| [../../results/](../../results/README.md) | One committed folder per stage for summaries, metrics and figures |

## How to run a stage in Claude Code

Two custom slash commands in `.claude/commands/` run the routine for you.

1. Make sure the last stage's branch is merged on GitHub (or this is day 1).
2. Open a terminal in the repo and start a **new** session named after the stage: `claude -n setup` (names are in the table below and in `start-task.md`).
3. Run `/start-task 1` (use `7a`/`7b` and `11a`/`11b` for the split days). It checks the session and working tree are clean, pulls `main`, creates the stage branch, reads `CLAUDE.md`, `docs/progress/` (current context, tracker, blockers, decisions, last done entries), `01-interfaces.md`, the licence register and the stage spec, warns if an earlier stage it depends on is not done, then shows a plan and **stops**.
4. Review the plan. For the core stages (2 to 11) press Shift+Tab until it shows plan mode and refine the plan there; leave plan mode when you are happy. For stages 1 and 12 to 15 the plan from `/start-task` is usually enough. Then say "go".
5. Build. Keep `make test` green as you go.
6. Run `/finish-task`. It runs lint and tests, walks the spec's **Done when** list, writes `results/<stage>/summary.md`, updates `docs/progress/` (ticks TASKS, appends an in-depth DONE entry, rewrites CONTEXT for the next session, logs decisions and blockers), refuses to commit audio, weights, `data/` or research-only packages, commits and pushes the branch to `origin`, and prints the PR link. It never merges.
7. Open the pull request from that link (the template has a checklist), review code **and** the progress docs, merge it yourself. Next stage: new session again.

Any time: `/status` shows what is done, what is open, your outside-world tasks and blockers, and what to do next. It changes nothing.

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
