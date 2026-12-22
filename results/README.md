# results/

One folder per stage, committed to git, so every result is traceable to a branch and a commit.

```
results/
├─ 01-setup/            smoke.md (model timings, VRAM)
├─ 02-listen-pipeline/  timings.md, golden lead-sheet notes
├─ 03-hand-model/       summary.md (test values, coverage)
├─ 04-arranger-v1/      summary.md, screenshot of the viewer
├─ 05-levels-capo/      playtest.md, monotonicity.csv
├─ 05b-instrumental-melody/ summary.md, timing.csv (Listen fix for instrumental songs)
├─ 06-indian-music/     summary.md, listening-notes.md, sa/drone/ornaments/slides/timing.csv
├─ 06b-melody-register/ summary.md, register/monotonicity/timing/capo_costs.csv (recognisability fix)
├─ 07a-eval-metrics/    summary.md
├─ 07b-tab-lm/          training.md (loss curve PNG, perplexity, config)
├─ 08-rerank-baselines/ summary.md, systems.csv (4 systems on dev songs), kbest.csv
├─ 09-backend/ … 11b-deploy/  summary.md (endpoints, latency, live URL)
├─ 12-benchmark/        summary.md, main_table.csv, ablations.csv, figures/*.png
├─ 13-pilot-study/      summary.md, stats.csv, figures/*.png (aggregates only)
├─ 14-paper/            summary.md (page count, open comments)
└─ 15-ship/             summary.md (release, arXiv id, video link)
```

## Every stage folder has
- `summary.md`: what was run (command, git SHA, config), key numbers, what looked wrong, next steps.
- Optional small files: CSV/JSON of metrics, PNG figures, short logs.

## Allowed here
- Text, CSV, JSON, PNG/SVG, each under 1 MB.
- Song references by manifest id (e.g. `IN-03`), not by title, if the repo will be public.

## Never here (put in `data/results/`, which is gitignored)
- Audio, stems, renders, model weights, checkpoints, large parquet files.
- Full tabs or lead sheets of copyrighted songs (the golden clip is fine).
- Raw pilot-study responses or anything with names or contact details.
- Saraga or DadaGP files or derivatives.
