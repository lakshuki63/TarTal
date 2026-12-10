---
description: Finish the current TarTal stage - run tests and checks, commit, push the branch to origin (never merge)
argument-hint: [optional extra note for the commit message]
allowed-tools: Bash(git status:*), Bash(git diff:*), Bash(git add:*), Bash(git commit:*), Bash(git push:*), Bash(git branch:*), Bash(git rev-parse:*), Bash(git log:*), Bash(git remote:*), Bash(git ls-files:*), Bash(make test:*), Bash(make lint:*), Bash(uv run:*), Bash(pnpm:*), Read, Glob, Grep
---

Finish the current stage. Stop at the first failure and tell me what to fix. **Never merge, never push to `main`, never force-push.** I review and merge myself.

## 1. Check the branch
- `git branch --show-current`. If it is `main` (or detached), STOP: "You are on main. Run /start-task <stage> in a new session first."
- Find the stage spec for this branch (table in `.claude/commands/start-task.md`).

## 2. Run the checks
1. `make lint` and `make test` (if the Makefile does not exist yet, as at the start of stage 1, run `uv run ruff check .` and `uv run pytest -q` if possible, and say what you ran). For stages that touch `web/`, also run `pnpm -C web lint` and `pnpm -C web test` if those scripts exist.
2. If anything fails: show the failing output, STOP, and offer to fix it. Do not commit red code.
3. Walk through the spec's **Done when** list and mark each item done / not done / needs me (e.g. "you played the tab"). Report it as a checklist. If items are not done, ask whether to push anyway as work in progress; if yes, the commit subject starts with `wip:`.

## 3. Safety check before committing
Run `git status --porcelain` and `git diff --stat`. STOP and ask me if any of these would be committed:
- anything under `data/`, `results/` (raw), or `.env`;
- audio (`*.wav *.mp3 *.flac *.m4a *.ogg`), weights (`*.pt *.pth *.ckpt *.onnx *.safetensors`), DadaGP/Saraga files, study responses;
- full tabs of copyrighted songs;
- any file over 5 MB.
Also confirm that `madmom` and MuScriptor do not appear in `pyproject.toml` / `uv.lock`.
If an interface changed, confirm `docs/plan/01-interfaces.md` was updated in this branch.

## 4. Commit
- Stage only the files that belong to this stage (`git add <paths>`; avoid a blind `git add -A` if unrelated files are present - list them and ask).
- Commit message (Conventional Commits), e.g.:
  ```
  feat(hand-model): mm geometry, fingering, rules, Fitts move cost

  Stage 3 of docs/plan. Done-when: 7/8 (Fitts fit script deferred).
  $ARGUMENTS
  ```

## 5. Push
- `git push -u origin <branch>`. On a network error retry up to 3 times. If the push is rejected because origin has new commits on this branch, STOP and tell me; do not force-push or rebase.

## 6. Report
Tell me:
- branch name, commit hash, tests passed (counts);
- the Done-when checklist with anything left for me;
- the compare link to open a pull request: `https://github.com/lakshuki63/TarTal/compare/main...<branch>?expand=1` (build it from `git remote get-url origin` if the remote differs);
- next step: "Review and merge on GitHub, then start the next stage in a NEW session: `claude -n <next session name>` and `/start-task <next stage>`."
