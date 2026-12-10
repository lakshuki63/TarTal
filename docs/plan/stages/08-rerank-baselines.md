# Day 8 · k-best + LM re-ranking, and baselines 1–3

**Branch:** `feat/rerank-baselines` · **Session:** `claude -n rerank-baselines` · **Depends on:** days 5, 7

## Goal
Arranger produces k ≈ 20 best paths per phrase and re-ranks them with the LM (when enabled). Baselines 1–3 produce Tab IR so the same metrics apply. After today the research system is complete.

## Interfaces
```python
# arrange/kbest.py
def kbest_viterbi(cands, trans_cost, k=20, start_state=None) -> list[tuple[list[int], float]]
# arrange/arranger.py
def arrange(ls, profile, level, options)   # per-phrase: k-best → (LM score if use_lm) → pick → carry last state to next phrase
# eval/baselines.py
def chords_only(ls, profile, level) -> TabIR          # system 1
def naive_tab(audio_path_or_cache, ls) -> TabIR       # system 2
def no_hand_model(ls, profile, level) -> TabIR        # system 3: span limit in frets instead of mm
```

## Steps
1. **k-best:** list-Viterbi keeping the top-k (cost, back-pointer) per state; per phrase of 8 bars (phrases from `sections`). Start state = last chosen candidate of the previous phrase, so phrases join smoothly.
2. **Re-rank:** `final = viterbi_cost − w_lm · len(tokens) · mean_logprob` (equivalently total log-prob); `w_lm` from level config. Keep both costs in the tab for analysis. If `use_lm` is false or no weights, take the Viterbi best.
3. **Baseline 1, chords only:** standard open/barre shape for each detected chord, strummed on beat 1 of each chord change (choose the lowest-position shape in the library, no hand-model filtering).
4. **Baseline 2, naive transcribe-then-tab:** Basic Pitch on the full mix (cache it), keep notes in guitar range (MIDI 40–88), keep the top note per onset (and up to 2 more below it), assign each note the lowest fret available, no search.
5. **Baseline 3, frets not mm:** same arranger, but replace the span rule and stretch cost with fret counts: `max_fret_span = 4` (or derived from `max_span_mm` at the 5th fret for each profile, state the rule in the paper), stretch = fret_span / 4.
6. CLI: `tartal arrange --system {full,chords,naive,nohand} --no-lm`.
7. Ablation switches for day 12: `--no-capo-search`, `--indian off`, `--no-lm`, `--frets-not-mm`.

## Tests / done when
- [ ] k-best: the first path equals plain Viterbi; costs non-decreasing; brute-force check on toy problems for k = 5.
- [ ] Re-rank never returns a tab that fails hand rules (all k paths are rule-valid).
- [ ] All 4 systems run on the golden song and 3 real songs, and `tartal eval` gives numbers for each.
- [ ] Arrange with k = 20 and LM on CPU (ONNX) < 5 s for a 4-minute song.
- [ ] Method section draft (`paper/method.tex`) has the cost function and k-best + re-rank paragraph.

## Licence notes
LM shipping still depends on DadaGP terms. Baseline 2 uses Basic Pitch (Apache-2.0).

## Risks and cuts
- k-best too slow: reduce K to 80 for k-best, or do beam search (width 64) with LM scoring at phrase ends.
- No LM: skip steps 1–2 except k-best (still useful for the agent's "give me another version").

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md and docs/plan/stages/08-rerank-baselines.md.
Plan per-phrase k-best Viterbi with boundary-state carry-over, optional LM re-ranking through LMScorer,
the three baselines (chords only, naive transcribe-then-tab, frets-not-mm), and ablation flags on the CLI.
Include a brute-force k-best test. All systems must output valid Tab IR for the metrics.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/08-rerank-baselines/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
