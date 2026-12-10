# Day 15 · Ship — MILESTONE: arXiv preprint

**Branch:** `release/v0.1` · **Session:** `claude -n ship` · **Depends on:** everything

## Goal
Paper submitted to arXiv, GitHub release v0.1, demo video, resume updated.

## Steps
1. **Paper:** final read; fix figures and references; arXiv checks (compiles with their TeX, all figure files included, no absolute paths, `.bbl` included). Category: cs.SD (cross-list eess.AS). Needs an endorsement for first-time submitters (asked on day 1). Submission usually appears after moderation, so "posted on day 15" means "submitted on day 15".
2. **Repo:** README polished (GIF, architecture, quick start, licences, legal note, citation block `CITATION.cff`), `THIRD_PARTY_NOTICES.md` final, licence guard green, CI green.
3. **Release:** merge to `main`, tag `v0.1.0`, GitHub release with changelog and links (demo, paper). No weights from research-only sources attached.
4. **Demo video (2 min):** upload a Bollywood song (use one you own; blur or keep the song identity minimal if you publish the video), show level 1 vs 4, change hand span from 120 to 80 mm, ask the agent "make the chorus easier". Keep audio of copyrighted songs short in the public video, or use the golden clip / your own recording.
5. **Resume:** fill the template from the build guide with real numbers from day 12–13. Only numbers you measured.
6. **Brief:** append decisions and results to the decision log; list what goes into the ISMIR 2027 version (more songs, full study, hand measurements, LM licensing).

## Done when
- [ ] arXiv submission ID received.
- [ ] `v0.1.0` release published; demo URL works.
- [ ] Video recorded; resume updated.

## Kickoff prompt
```
Read CLAUDE.md and docs/plan/stages/15-ship.md. Help me prepare release v0.1.0: README polish with
quick start and licences, CITATION.cff, changelog, final licence-guard and CI checks, and an arXiv-ready
source bundle of paper/ (check for missing files and absolute paths). Do not attach any weights or data.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/15-ship/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
