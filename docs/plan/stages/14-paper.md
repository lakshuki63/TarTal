# Day 14 · Paper writing

**Branch:** `docs/paper` · **Session:** `claude -n paper` · **Depends on:** days 12, 13 (and method notes from days 5–8)

## Goal
A complete draft in ISMIR format (6 pages + references): method, experiments and results first, then introduction and related work, then abstract.

## Files
`paper/main.tex` (ISMIR LaTeX template, downloaded from the ISMIR site for the current year), `paper/sections/{intro,related,method,experiments,study,discussion,conclusion}.tex`, `paper/refs.bib`, `paper/figures/`, `paper/tables/`, `Makefile` target `make paper` (latexmk).

## Outline (from the build guide)
| Section | Content | Length |
|---|---|---|
| 1 Introduction | Arrangement ≠ transcription; players differ in hands and level; Indian music is underserved; 4 contributions | 0.75 p |
| 2 Related work | Song2Guitar (ISMIR 2017, also Viterbi; say so), Pop2Guitar/MultiCover (arXiv 2612.13366), piano cover generation, MIDI-to-tab, difficulty estimation, Indian MIR (tonic identification, Saraga) | 0.75 p |
| 3 Method | Lead-sheet extraction; hand model with `d(n)` formula and the 126.6 vs 67.0 mm example; rules and costs; Fitts move; k-best Viterbi + LM re-rank; levels; Indian handling | 2 p |
| 4 Experiments | 20-song set, 4 systems, 6 metrics, ablations, pilot | 1.5 p |
| 5 Discussion | Failures (1–2 examples), limits, ethics and copyright | 0.5 p |
| 6 Conclusion | Summary, future work (larger study, end-to-end model, more Indian genres) | 0.25 p |

## Steps
1. Method from your notes; one figure: the pipeline diagram; one: mm vs fret span illustration.
2. Experiments from `paper/tables` and figures; every number traceable to `data/results/benchmark.parquet` (`\input` generated tables, do not retype numbers).
3. Claims checklist: each of the 4 contributions has a result that supports it; if the LM was cut, contribution 2 becomes "difficulty-controllable arranger" and the LM moves to future work.
4. Related work from the companion research plan's references; verify each citation (title, venue, year) before adding to `refs.bib`.
5. Copyright: no full tabs of film songs; musical examples from the golden clip; describe songs by category (e.g. "Hindi film ballad, 2010s"), not by title, unless short title lists are OK with your adviser.
6. Code and demo links: GitHub repo with licence; demo URL.
7. Ask your adviser/endorser to read it tonight or tomorrow morning.

## Done when
- [ ] PDF builds with `make paper`, within 6 pages + references.
- [ ] All numbers come from generated tables.
- [ ] Honest statement of overlap with Song2Guitar.

## Risks and cuts
- Page overflow: move ablation details and the study procedure to an appendix in the arXiv version (arXiv has no page limit; keep the ISMIR-length version for later).

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/stages/14-paper.md, the brief's novelty section, results/12-benchmark/summary.md
and the pilot draft. Help me draft the ISMIR-format paper section by section, starting with Method and
Experiments. Tables and numbers must be \input from generated files. Flag any claim that the results do not
support, and keep the Song2Guitar overlap explicit.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/14-paper/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
