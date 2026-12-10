# Day 5 · Levels, textures and capo search — MILESTONE: playable level-1 tab

**Branch:** `feat/levels-capo` · **Session:** `claude -n levels-capo` · **Depends on:** day 4

## Goal
All five levels change limits, weights and texture (not the algorithm), and the arranger picks the best capo 0–7. End of day: you sit down with your guitar and play a level-1 tab of a real song.

## Interfaces
```python
# arrange/textures.py
TEXTURES = {"melody_open_bass", "melody_bass_13", "arpeggio", "fingerstyle_alt_bass", "fingerstyle_full"}
def accompaniment(ev: Event, texture: str, chord_voicing: Voicing | None) -> list[list[Note]]   # options to combine with melody
# arrange/capo.py
def search_capo(ls, profile, level, options) -> tuple[int, TabIR, dict[int, float]]   # best capo, tab, cost per capo
```

## Files to create
`src/tartal/arrange/{textures,capo}.py`, update `candidates.py`, `arranger.py`, `configs/levels.yaml` (all 5), tests, `results/05-levels-capo/playtest.md`.

## Steps
1. **Textures** (from the brief's table):
   - L1 `melody_open_bass`: melody on strings 1–3 only; open-string bass (E/A/D) on beat 1 if it is a chord tone, else none; 8th-note minimum (merge 16ths, keep the first pitch).
   - L2 `melody_bass_13`: melody + bass on beats 1 and 3, frets 0–7.
   - L3 `arpeggio`: melody + bass on beat 1 + one or two chord tones filling between melody notes (simple p-i-m pattern on free 8ths).
   - L4 `fingerstyle_alt_bass`: alternating bass (root–fifth) on every beat + melody; chord voicings from the shape library, barres allowed.
   - L5 `fingerstyle_full`: L4 + fills on held notes, ornaments as techniques (day 6), up to fret 15.
2. **Candidates with voicings** (L3+): for each event, voicings of the current chord that keep the melody on top, filtered by hand rules; cap K at 150 by local cost.
3. **Capo search:** run the full arrangement for capo 0–7 (in parallel with `concurrent.futures` if slow) and keep the lowest total cost. Store per-capo costs in `tab.summary` for the paper's ablation (capo on/off) and the agent ("why capo 2?").
4. **Difficulty score** (`eval/difficulty.py`, used by day 7 metrics and tests): weighted mean of normalised max span, mean fingers, barres per bar, moves per second above Fitts limit, mean position. Keep the weights in config.
5. **Playtest:** arrange 2 real songs at level 1 for your hand (measure your span: frets 1+4, 1+5, 2+6 on low E). Play them. Write what was awkward in `day05-playtest.md`, fix the weights, repeat once.

## Tests / done when
- [ ] Level monotonicity on the golden song and 3 real songs: difficulty(L1) < L2 < L3 < L4 < L5 (or ≤ with a written reason).
- [ ] Level-1 output never uses a barre, never exceeds fret 5 (rel), melody only on strings 1–3.
- [ ] Capo search returns a capo in 0–7, and with `capo=0` forced the cost is ≥ the auto result.
- [ ] Smaller `max_span_mm` never increases the number of shapes over that span (sanity).
- [ ] **You played a level-1 tab of a real song end to end.** Note the song id in the brief's decision log.

## Licence notes
None new.

## Risks and cuts
- If the milestone fails: stop adding features. Day 6 morning = fix the core (most common causes: bad melody notes from Listen, quantisation errors, move cost weights).
- Cut levels 2 and 4 if needed (keep 1, 3, 5).
- **Decision point tonight:** DadaGP reply? If not, decide SynthTab or physics-only (see 02 §5).

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md and docs/plan/stages/05-levels-capo.md.
Plan levels 1–5 as config (limits, weights, texture) with no algorithm change, the five textures,
chord-voicing candidates for levels 3+, capo search over 0–7 with per-capo costs saved, and the
difficulty score in eval/difficulty.py. Add monotonicity tests across levels. Keep arrange time
under 2 s per capo for a 4-minute song; profile before optimising.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/05-levels-capo/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
