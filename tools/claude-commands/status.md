---
description: Show TarTal progress - stage statuses, today's items, open blockers, what to do next (read-only)
allowed-tools: Bash(git status:*), Bash(git branch:*), Bash(git log:*), Read, Glob, Grep
---

Read-only. Do not edit any file.

Read `docs/progress/TASKS.md`, `docs/progress/BLOCKERS.md`, `docs/progress/CONTEXT.md` ("Where we are" and "Notes for the next stage"), and `git branch --show-current` + `git status --short`.

Report in under 25 lines:
1. Current branch and whether the working tree is clean.
2. Stage overview: done / wip / not started, as one compact line per stage that is not "not started", plus the next stage to start.
3. For the current or next stage: its open checklist items.
4. Your outside-world tasks that are still open and due by now (compare with the day in TASKS.md).
5. Open blockers that affect the next two stages, with their fallback.
6. One-line recommendation: what to do next (e.g. "merge PR for stage 3, then `claude -n arranger-v1` and `/start-task 4`").
