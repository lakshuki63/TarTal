# docs/progress — the project's memory between sessions

Every Claude Code session starts cold. These files are how one stage hands over to the next. `/start-task` reads them before planning; `/finish-task` updates them before pushing. Review them in each pull request like code.

| File | What it holds | Who writes it | Style |
|---|---|---|---|
| [CONTEXT.md](CONTEXT.md) | **Current state of the system**: what exists, where, how to run it, live interfaces, gotchas, notes for the next stage | `/finish-task` (rewrites the sections that changed) | Short, always current; no history |
| [DONE.md](DONE.md) | **In-depth log of every finished stage**: what was built and why, files, tests, results, deviations from the spec, PR link | `/finish-task` (appends one entry) | Append-only, newest at the bottom |
| [TASKS.md](TASKS.md) | **Tracker**: every stage and its "Done when" items with status, plus your outside-world tasks | `/finish-task` ticks; you tick your own tasks | Checkboxes |
| [DECISIONS.md](DECISIONS.md) | **Decision log**: choices that change scope, design or the paper (e.g. "LM cut", "capo prior weight 0.5") | whoever decides; `/finish-task` adds the stage's decisions | Append-only, dated |
| [BLOCKERS.md](BLOCKERS.md) | **Open questions and things waiting on someone** (DadaGP reply, endorsement, VRAM) | anyone; `/start-task` shows open ones | Move to "Resolved" when closed |

Results of each stage go in [`results/<stage>/`](../../results/README.md).

Rule of thumb: if the next session would need to know it, it goes in CONTEXT.md. If a reviewer or the paper would want the story, it goes in DONE.md.
