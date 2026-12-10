---
description: Finish the current TarTal stage - run checks, write results and progress docs, commit, push the branch (never merge)
argument-hint: [optional note, e.g. "wip" or a comment for the log]
allowed-tools: Bash(git status:*), Bash(git diff:*), Bash(git add:*), Bash(git commit:*), Bash(git push:*), Bash(git branch:*), Bash(git rev-parse:*), Bash(git log:*), Bash(git remote:*), Bash(git ls-files:*), Bash(make test:*), Bash(make lint:*), Bash(uv run:*), Bash(pnpm:*), Bash(date:*), Read, Write, Edit, Glob, Grep
---

Finish the current stage. Stop at the first failure and tell me what to fix. **Never merge, never push to `main`, never force-push.** I review and merge myself.

## 1. Check the branch
- `git branch --show-current`. If it is `main` (or detached), STOP: "You are on main. Run /start-task <stage> in a new session first."
- Find the stage, spec and results folder for this branch (table in `.claude/commands/start-task.md`, folder names in `results/README.md`).

## 2. Run the checks
1. `make lint` and `make test`. If the Makefile does not exist yet (start of stage 1), run `uv run ruff check .` and `uv run pytest -q` if possible and say what you ran. For stages that touch `web/`, also `pnpm -C web lint` and `pnpm -C web test` if those scripts exist.
2. If anything fails: show the failing output, STOP, and offer to fix it. Do not commit red code.
3. Walk through the spec's **Done when** list and mark each item done / not done / needs me. Show it as a checklist. If items are not done, ask whether to push as work in progress; if yes (or `$ARGUMENTS` contains "wip"), the stage status is **wip** and the commit subject starts with `wip:`.

## 3. Write the results folder
In `results/<stage-folder>/`:
- `summary.md` with: date, branch, commit-to-be, exact commands run, config used, key numbers (timings, metrics, test counts), what looked wrong, next steps.
- Any small artefacts the spec names (CSV, JSON, PNG, short logs), each under 1 MB.
- Follow `results/README.md`: no audio, weights, copyrighted tabs, raw study data. Raw/big outputs go to `data/results/` (gitignored).

## 4. Update the progress docs (these make the next session work)
1. **`docs/progress/TASKS.md`**: tick (`[x]`) only items you verified, `[~]` for partial or waiting on me, `[-]` for cut. In the overview table set Status (done / wip), Started (date of the branch's first commit), Finished (today), PR (compare link until a PR exists), Results folder.
2. **`docs/progress/DONE.md`**: append one entry using the template at the top of that file. Be specific and in depth: approach, main functions, files added/changed, interfaces, tests (counts), Done-when score, results with links, **deviations from the spec and why**, decisions, rough time spent.
3. **`docs/progress/CONTEXT.md`**: rewrite the sections that changed so the file describes the system as it is now: "Where we are", environment, module map (status + entry point), "How to run" (only commands that really work), interfaces in force (list deviations from `01-interfaces.md`), config/weights, gotchas learned, and **"Notes for the next stage"** (what the next stage must know or watch out for). Update the "Last updated" line. Keep it under ~150 lines; move history to DONE.md.
4. **`docs/progress/DECISIONS.md`**: append a row for each decision made in this stage (including cuts and weight choices that matter for the paper).
5. **`docs/progress/BLOCKERS.md`**: add new blockers; move resolved ones to "Resolved" with the outcome.
6. If an interface changed, confirm `docs/plan/01-interfaces.md` was updated in this branch; if not, update it now and say so.

Show me a short diff summary of these docs before committing.

## 5. Safety check before committing
Run `git status --porcelain` and `git diff --stat`. STOP and ask me if any of these would be committed:
- anything under `data/` or `.env`;
- audio (`*.wav *.mp3 *.flac *.m4a *.ogg`), weights (`*.pt *.pth *.ckpt *.onnx *.safetensors`), DadaGP/Saraga files, study responses;
- full tabs of copyrighted songs;
- any file over 5 MB (1 MB inside `results/`).
Also confirm `madmom` and MuScriptor are not in `pyproject.toml` / `uv.lock`.

## 6. Commit
- Stage the stage's code, tests, configs, `results/<stage-folder>/` and `docs/progress/` (avoid a blind `git add -A` if unrelated files are present; list them and ask).
- Conventional Commits message, e.g.:
  ```
  feat(hand-model): mm geometry, fingering, rules, Fitts move cost

  Stage 3 of docs/plan. Done-when 7/8 (Fitts fit script deferred, see DONE.md).
  Results: results/03-hand-model/summary.md
  ```

## 7. Push
`git push -u origin <branch>`. On a network error retry up to 3 times. If the push is rejected because origin has new commits on this branch, STOP and tell me; do not force-push or rebase.

## 8. Report
Tell me:
- branch, commit hash, tests passed (counts), Done-when score;
- what I still need to do (from `[~]` items and BLOCKERS);
- the PR link: `https://github.com/lakshuki63/TarTal/compare/main...<branch>?expand=1` (build it from `git remote get-url origin` if the remote differs);
- next step: "Review the PR (code + docs/progress + results), merge it, then start the next stage in a NEW session: `claude -n <next session name>` and `/start-task <next stage>`."

Note for the split days (7a/7b, 11a/11b): both branches edit `docs/progress/`. Merge one PR first; if the second conflicts, resolve by keeping both entries.
