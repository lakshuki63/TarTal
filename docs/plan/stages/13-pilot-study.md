# Day 13 · Pilot study analysis

**Branch:** `exp/pilot-study` · **Session:** `claude -n pilot` · **Depends on:** recruitment from day 1, form sent on day 11 evening, renders from day 12

## Goal
Collect playability ratings, blind level rankings and name-that-tune answers; run the statistics; make figures. Label it a pilot in the paper.

## Prepare before today (days 8–11)
- **Participants:** 8–12 guitarists, mixed beginners and intermediates. Record anonymous ID, hand span (frets 1+4 / 1+5 / 2+6 test), guitar type/scale length, self-rated level, years playing.
- **Materials:** 3 songs × 3 levels from TarTal and from one baseline (system 3 is the fairest, system 2 the most dramatic; choose system 3 for the paper's claim), tabs as images (render alphaTab to PNG with Playwright), unlabelled, random order per participant. Personalise TarTal tabs to each participant's span if time allows; otherwise use the average profile and say so.
- **Name-that-tune:** 10 listeners, 15-second renders per system, free-text song name.
- **Form:** Google Forms (or similar) with consent text at the top: purpose, what is collected (no names stored with answers), voluntary, can withdraw, contact. Follow your college's ethics guidance from day 1.

## Steps (today)
1. Export responses to CSV into `data/study/` (gitignored).
2. `src/tartal/eval/study.py`: clean, map anonymous IDs, compute per-condition medians and IQR; Wilcoxon signed-rank (TarTal vs baseline playability, paired per participant × song); effect size r = Z/√N; Kendall's τ between intended and perceived level order; name-that-tune recognition rate per system (lenient string match + manual check).
3. Optional: LightGBM difficulty predictor on hand-model features vs ratings, only if ≥ 50 ratings; otherwise report Spearman correlation between difficulty score and ratings.
4. Figures: rating distributions per system (box/strip plot); level-ranking agreement; recognition rate bars.
5. Write `paper/sections/study.tex` draft with N, procedure, results, limitations.

## Done when
- [ ] Stats script reproduces all numbers from the CSV.
- [ ] 2–3 figures in `paper/figures/`.
- [ ] Limitations paragraph written (small N, convenience sample, songs chosen by the author).

## Licence / ethics notes
Never commit raw responses. Report aggregates only. Delete contact details after the study.

## Risks and cuts
- Fewer than 8 responses: report descriptively, automatic metrics remain the main result; plan the full study for ISMIR.
- Cut: personalised tabs per participant; LightGBM predictor.

## Kickoff prompt
```
Read CLAUDE.md and docs/plan/stages/13-pilot-study.md. Plan eval/study.py: load the anonymised form CSV
from data/study, compute medians/IQR, Wilcoxon signed-rank with effect sizes, Kendall's tau for level order,
recognition rates, and make the figures. No raw responses in git. Then help me draft paper/sections/study.tex.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/13-pilot-study/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
