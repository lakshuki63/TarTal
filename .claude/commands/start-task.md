---
description: Start a TarTal stage in a fresh session - sync main, create the stage branch, load its spec, propose a plan
argument-hint: <stage: 1-15, 7a, 7b, 11a, 11b>
allowed-tools: Bash(git status:*), Bash(git switch:*), Bash(git pull:*), Bash(git fetch:*), Bash(git branch:*), Bash(git rev-parse:*), Bash(git log:*), Read, Glob, Grep
---

You are starting TarTal stage **$ARGUMENTS**. Follow these steps in order and stop at the first failure.

## 1. Fresh-session check
- If this conversation already contains work on another task or stage, STOP and tell me:
  "Start a new session first: exit, then run `claude -n <stage-name>` and `/start-task $ARGUMENTS`."
- If `$ARGUMENTS` is empty or not in the table below, STOP and show the table.

## 2. Map the stage to its branch and spec

| Stage | Branch | Spec | Session name |
|---|---|---|---|
| 1 | `chore/setup` | `docs/plan/stages/01-setup.md` | setup |
| 2 | `feat/listen-pipeline` | `docs/plan/stages/02-listen-pipeline.md` | listen |
| 3 | `feat/hand-model` | `docs/plan/stages/03-hand-model.md` | hand-model |
| 4 | `feat/arranger-v1` | `docs/plan/stages/04-arranger-v1.md` | arranger-v1 |
| 5 | `feat/levels-capo` | `docs/plan/stages/05-levels-capo.md` | levels-capo |
| 6 | `feat/indian-music` | `docs/plan/stages/06-indian-music.md` | indian |
| 7a | `feat/eval-metrics` | `docs/plan/stages/07-tab-lm-and-metrics.md` (part 7A) | eval-metrics |
| 7b | `feat/tab-lm` | `docs/plan/stages/07-tab-lm-and-metrics.md` (part 7B) | tab-lm |
| 8 | `feat/rerank-baselines` | `docs/plan/stages/08-rerank-baselines.md` | rerank-baselines |
| 9 | `feat/backend-api` | `docs/plan/stages/09-backend.md` | backend |
| 10 | `feat/frontend` | `docs/plan/stages/10-frontend.md` | frontend |
| 11a | `feat/agent` | `docs/plan/stages/11-agent-deploy.md` (part 11A) | agent |
| 11b | `chore/deploy` | `docs/plan/stages/11-agent-deploy.md` (part 11B) | deploy |
| 12 | `exp/benchmark` | `docs/plan/stages/12-benchmark.md` | benchmark |
| 13 | `exp/pilot-study` | `docs/plan/stages/13-pilot-study.md` | pilot |
| 14 | `docs/paper` | `docs/plan/stages/14-paper.md` | paper |
| 15 | `release/v0.1` | `docs/plan/stages/15-ship.md` | ship |

`7` means `7a`, `11` means `11a` (tell me the other part exists).

## 3. Sync main and create the branch
1. `git status --porcelain` - if anything is uncommitted, STOP and list it. Do not stash or discard anything.
2. `git switch main` then `git pull --ff-only origin main`. If the pull fails, STOP and show the error.
3. If the branch already exists locally or on origin (`git branch -a --list "*<branch>"`), STOP and ask me whether to resume it (`git switch <branch>`) or pick another name. Never delete or reset branches.
4. `git switch -c <branch>`.
5. Show `git branch --show-current` and the last commit on main.

## 4. Load context
Read, in this order: `CLAUDE.md`, `docs/plan/README.md`, `docs/plan/01-interfaces.md`, `docs/plan/02-risks-and-licences.md` (licence register + cut order), and the stage spec (only the relevant part for 7a/7b/11a/11b). Read `docs/plan/00-brainstorm-and-plan.md` for stage 1.
Then glance at what earlier stages already built (`git log --oneline -15`, `ls src/tartal` if it exists) so the plan builds on real code, not on the spec alone.

## 5. Propose the plan and wait
Using the spec's **Kickoff prompt** as the brief, write a plan:
- files to create/change, in order;
- tests to write first (from **Done when**);
- any interface change, which must also update `docs/plan/01-interfaces.md`;
- licence checks from the spec;
- risks and which cut option you would use if the day overruns;
- anything I must do myself (emails, downloads, measuring my hand, playing a tab).

Then STOP. Do not create or edit any file until I approve the plan. End with:
"Branch `<branch>` is ready. Approve the plan (or switch to plan mode with Shift+Tab to refine it). When the stage is done, run `/finish-task`."
