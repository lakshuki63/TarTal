# Day 7 · Tab LM data + training, and the 6 evaluation metrics

Two branches, two sessions. **Do metrics first** (morning) if you are behind; the LM is optional.

---

## 7A · Evaluation metrics

**Branch:** `feat/eval-metrics` · **Session:** `claude -n eval-metrics` · **Depends on:** days 4–6

### Goal
Six metric functions that take a Tab IR (+ lead sheet + profiles) and return numbers, plus a CLI to compute them for a folder of tabs.

### Interfaces
```python
# eval/metrics.py
def melody_accuracy(tab, ls) -> float           # top voice vs lead-sheet melody; mir_eval raw pitch/chroma accuracy, octave-tolerant
def chord_coverage(tab, ls) -> float            # share of chord-bearing beats where the tab sounds root and third
def reach_rate(tab, spans=(80,100,120)) -> dict # % of shapes with span_mm ≤ span, per profile
def stretch_and_moves(tab) -> dict              # max span mm, count of moves where Fitts MT > dt
def monotonicity(tabs_by_level) -> float        # share of adjacent level pairs where difficulty rises
def indian_checks(tab, ls, sa_annot_hz=None) -> dict   # Sa error cents (if annotation), % glides written as slides on one string
```

### Files
`src/tartal/eval/{metrics,difficulty}.py`, `src/tartal/render/midi.py` (tab → MIDI with pretty_midi, used for melody accuracy and audio renders), CLI `tartal eval <tabs_dir> --out results.csv`, tests.

### Steps
1. Tab → note list (onset s, offset s, midi) via beats; top voice = highest pitch per event.
2. Melody accuracy with `mir_eval.melody` on a 10 ms grid; report both raw pitch accuracy and raw chroma accuracy (octave-tolerant).
3. Chord coverage per beat: chord-bearing = label ≠ N and confidence ≥ 0.45.
4. Reach rate: for each event with ≥ 2 fretted notes, recompute span in mm for each profile span (recompute so it is valid for any tab, including baselines).
5. Fast moves: reuse `hand.costs` Fitts with default a, b.
6. Monotonicity and Indian checks as above.
7. Results schema: one row per (song, system, level, profile) with all metrics → CSV + parquet.

### Done when
- [ ] Unit tests with hand-built tiny tabs where the answers are known by hand.
- [ ] `tartal eval` runs on the 5 songs × levels 1/3/5 you already have.

---

## 7B · Tab language model

**Branch:** `feat/tab-lm` · **Session:** `claude -n tab-lm` · **Depends on:** day 5 decision on data

### Goal
Tokeniser shared by training and scoring, a ~11M-param decoder-only Transformer trained on guitar tracks (DadaGP or fallback), exported to ONNX, with a `score(phrase_tokens) -> mean log-prob` function.

### Interfaces
```python
# lm/tokenizer.py   (01-interfaces §6)
def tab_to_tokens(tab_or_phrase) -> list[str]; def encode(tokens) -> list[int]; VOCAB: list[str]
# lm/dadagp.py
def convert_dadagp(src_dir, out_dir)          # keep one guitar track, map to our tokens, shard to .npy
# lm/model.py  (6 layers, d=384, 6 heads, ctx 512, tied embeddings)
# lm/train.py  (fp16/bf16, AdamW, cosine LR, batch 8 × accum 4, transpose augmentation ±(0..5) frets where valid)
# lm/export.py (ONNX opset 17, dynamic seq length)
# lm/scorer.py
class LMScorer: def __init__(onnx_path); def score(tokens: list[str]) -> float
```

### Files
`src/tartal/lm/*.py`, `kaggle/train_tab_lm.ipynb` (installs the repo from GitHub, mounts the dataset, runs `train.py`), `tests/unit/lm/`.

### Steps
1. Tokeniser + round-trip test on our own tab IR.
2. Data conversion. DadaGP token files already use `note:sX:fY` style; filter to one guitar instrument, drop effects, map waits to our quantised set. Split by song: 95/2.5/2.5.
3. Augmentation: shift all frets by +k (k ≤ 5) when the highest fret stays ≤ 24, and −k when the lowest fretted note stays ≥ 1 (open strings stay open only if k = 0; otherwise drop the sample).
4. Model in plain PyTorch (no extra deps). Check param count ≈ 11M.
5. Train on Kaggle (P100/T4): checkpoints every 30 minutes to `/kaggle/working`, log val loss and perplexity. Overnight on the 3050 is the fallback.
6. Export ONNX; parity test PyTorch vs onnxruntime on 10 sequences (abs diff < 1e-3).
7. Upload weights privately (Kaggle dataset or HF private repo); `scripts/fetch_weights.py` gets them.

### Done when
- [ ] Training started (loss falling) before you sleep.
- [ ] Tokeniser and model shape tests pass in CI on CPU with a tiny config.

### Licence notes
DadaGP terms decide whether the LM can ship. Until confirmed: `TARTAL_USE_LM=false` in production, LM used for research results only. Do not commit DadaGP files or derived shards.

### Risks and cuts
- No data → skip 7B entirely, write "physics-only; LM future work" in the decision log, and spend the time on metrics and day-8 baselines.
- Kaggle session dies: resume from the last checkpoint (`train.py --resume`).

### Kickoff prompts
```
[7A] Read CLAUDE.md, docs/plan/01-interfaces.md and docs/plan/stages/07-tab-lm-and-metrics.md (7A).
Plan the six metric functions, tab→MIDI conversion and `tartal eval`. Write tiny hand-checkable tests first.
Metrics must work on any Tab IR, including baselines that did not use the hand model.

[7B] Read CLAUDE.md, docs/plan/01-interfaces.md (§6) and docs/plan/stages/07-tab-lm-and-metrics.md (7B).
Plan the tab LM: tokenizer shared with scoring, DadaGP conversion to one guitar track, 11M-param
decoder-only Transformer in plain PyTorch, mixed-precision training with resume, a Kaggle notebook,
ONNX export with a parity test, and LMScorer. Never commit dataset files or weights.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/07a-eval-metrics/`, `results/07b-tab-lm/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
