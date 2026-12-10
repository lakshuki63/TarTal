# Day 12 · Benchmark run and ablations

**Branch:** `exp/benchmark` · **Session:** `claude -n benchmark` · **Depends on:** days 7, 8 (and all features frozen)

## Goal
20 songs × 3 levels (1, 3, 5) × 4 systems × 3 hand profiles, all 6 metrics, plus 4 ablations, in one reproducible command. Results tables and draft figures for the paper.

## Files
`src/tartal/eval/benchmark.py`, `configs/benchmark.yaml`, `kaggle/benchmark.ipynb` (Listen pass on GPU if the laptop is too slow), `src/tartal/eval/figures.py`, `data/results/` (raw, gitignored), `results/12-benchmark/` (committed summary, tables as CSV, figure PNGs), `paper/tables/*.tex` and `paper/figures/*.pdf` (committed; numbers only, no song audio or tabs).

## Steps
1. Freeze code: tag `bench-v1` before running; record git SHA, model versions and configs in every results row.
2. **Listen pass** for all 20 songs (cached). On 4 GB VRAM expect about 1–3 min per song on GPU; or run on Kaggle and download the lead sheets (lead sheets are small JSON; do not upload songs to public places; a private Kaggle dataset is acceptable for your own files, check your comfort with this).
3. **Arrange pass** (CPU, fast): systems {chords, naive, nohand, full} × levels {1,3,5} × profiles {80,100,120}. Naive baseline is profile-independent.
4. **Ablations** (full system): mm vs frets (= system 3), LM on/off, Indian handling on/off (10 Indian songs only), capo search on/off.
5. **Metrics:** `tartal eval` over everything → `data/results/benchmark.parquet` (raw, gitignored).
6. **Tables:** main table (systems × metrics, mean ± std over songs, split Indian/Western); ablation table; monotonicity per system.
7. **Figures:** (a) reach rate vs hand span per system; (b) difficulty by level per system (monotonicity); (c) one example bar at levels 1/3/5 drawn from the golden clip (not a copyrighted song); (d) Sa error on Saraga.
8. **Audio renders** for name-that-tune: tab → MIDI → FluidSynth → 15-second MP3 per system for the study songs (private, not committed).
9. Paired tests on per-song metrics (Wilcoxon signed-rank, full vs each baseline), effect sizes; `eval/stats.py`.

## Done when
- [ ] One command `tartal bench configs/benchmark.yaml` reproduces all tables from cached lead sheets.
- [ ] Main table, ablation table and 3 figures exist in `paper/`.
- [ ] Results summarised in `results/12-benchmark/summary.md` with honest notes on failures (pick 1–2 bad examples for the discussion section).
- [ ] Resume bullet blanks can now be filled with real numbers (e.g. % unplayable shapes vs naive baseline).

## Licence notes
Saraga and film songs: metrics only. Figures use the golden clip for musical examples.

## Risks and cuts
- Some songs fail in Listen: log and exclude with a stated reason; do not tune on test songs after seeing results (state which songs were used for tuning on days 5–6: mark them as dev songs, report them separately if possible).
- Time: if short, run levels 1 and 3 only for 2 profiles.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/stages/12-benchmark.md and configs from earlier stages.
Plan a reproducible benchmark runner driven by configs/benchmark.yaml: cached Listen pass, arrange pass over
systems × levels × profiles, ablations, metrics to parquet with git SHA and versions in each row, LaTeX tables,
matplotlib figures, Wilcoxon tests, and FluidSynth audio renders for the study. Nothing copyrighted goes into
the repo; figures use the golden clip for musical examples.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/12-benchmark/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
