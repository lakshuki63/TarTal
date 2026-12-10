# TarTal — done log

> One entry per finished (or pushed-as-wip) stage, appended by `/finish-task`. In depth: a reviewer, your future self and the paper should be able to understand what was built and why without reading the code. Newest at the bottom.

## Entry template

```
## Stage <n> · <title> — <done | wip>
- Date: <YYYY-MM-DD> · Branch: `<branch>` · Commit: `<sha>` · PR: <link or "not opened yet">
- Session: `claude -n <name>`

### What was built
<3–10 sentences: the approach, the main functions/classes, how it fits the pipeline>

### Files
- Added: …
- Changed: …

### Interfaces
<new or changed contracts; "none" if unchanged; confirm 01-interfaces.md updated>

### Tests and checks
- `make test`: <passed/failed counts> · lint: <ok>
- Done-when: <x/y> — list any item not done and why

### Results
<key numbers; link to results/<stage>/summary.md and figures>

### Deviations from the spec
<what differs from docs/plan/stages/<file> and why>

### Decisions and open issues
<link to DECISIONS.md / BLOCKERS.md entries>

### Time spent
<rough hours; where the time went>
```

---
