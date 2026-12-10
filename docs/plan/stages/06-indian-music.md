# Day 6 · Indian-music features

**Branch:** `feat/indian-music` · **Session:** `claude -n indian` · **Depends on:** days 2–5

## Goal
Sa estimation and Sa-aligned capo, drone mode, raga filter, gamak-to-technique segmentation and tala grouping, tested on 5 Indian songs. Contribution 3 of the paper.

## Interfaces
```python
# indian/tonic.py
def estimate_sa(f0_hz, f0_conf, other_stem_chroma, bass_notes) -> Tonic   # pc, hz, confidence
# indian/raga.py
def allowed_pcs(melody_notes, sa_pc, min_share=0.02) -> list[int]
# indian/drone.py
def drone_regions(chords, n_slots, conf_thresh=0.45, window_bars=4) -> list[Region]
# indian/gamak.py
def segment_f0(t, f0_cents, conf, beat_grid) -> list[Note]   # notes with ornament = slide | vibrato | bend | grace
# indian/tala.py
TALAS = {"dadra": 6, "rupak": 7, "keherwa": 8, "teentaal": 16}
def regroup(beats, tala, sam_beat) -> list[Beat]
```
Hooks: `listen/pipeline.py` calls these when `indian_mode` is `auto` (triggered if drone ratio > 0.3 or the manifest says Indian) or `on`; `arrange` reads `drone`, `key.allowed_pcs`, ornaments, `meter.tala`.

## Files to create
`src/tartal/indian/{tonic,raga,drone,gamak,tala}.py`, changes in `listen/pipeline.py`, `arrange/candidates.py`, `arrange/capo.py`, `arrange/textures.py`, `render/alphatex.py` (techniques), tests with synthetic f0 curves, `scripts/eval_tonic_saraga.py`.

## Steps
1. **Sa estimation:** fold voiced f0 to one octave in 10-cent bins weighted by confidence, smooth. Candidate Sa = top 5 histogram peaks. Score each: `hist(Sa) + 0.7·hist(Pa = Sa+700c) + 0.5·drone_chroma(Sa) + 0.3·bass_share(Sa)`. Pick the best. Keep `hz` (for cents error) and `pc`.
2. **Sa-aligned capo:** capo `c` in 0–7 such that an open string E/A/D (pc 4/9/2) + c = Sa pc. Prefer the smallest; add it as a strong prior to the capo search (bonus, not a hard rule), so the open string can ring as drone.
3. **Drone mode:** sliding window of 4 bars; drone if mean chord confidence < 0.45 or ≥ 50 % `N` labels. In drone regions, texture accompaniment = open-string Sa on beat 1 (sam) and Pa where available, no chord voicings.
4. **Raga filter:** allowed pcs = pcs (relative to Sa) with ≥ 2 % of voiced melody duration. Reject accompaniment notes outside the set (melody is never filtered).
5. **Gamak segmentation** (replace generic note segmentation when Indian mode is on):
   - Cents relative to Sa, 10 ms hop, median filter 50 ms.
   - **Steady:** |slope| < 300 cents/s for ≥ 80 ms and std < 35 cents → note at nearest semitone.
   - **Glide (meend):** monotonic change ≥ 80 cents within 50–400 ms between two steady parts → `slide` from the first to the second note; arranger forces both on the same string.
   - **Oscillation (gamak/andolan):** detrended cents with ≥ 2 zero-crossings at 3–9 Hz and 30–200 cents amplitude → `vibrato` on the centre note; if the centre is off a semitone by > 35 cents at level 5 → `bend`.
   - Short (< 60 ms) approach note → `grace`.
   - Levels 1–2 drop ornaments (keep the main note); levels 3–4 keep slides; level 5 keeps all.
6. **Tala:** lead sheet `meter.tala` and `sam_beat` set by the user (CLI flag now, UI on day 10). Regroup beats into cycles; bar lines follow vibhag (e.g. teentaal 4+4+4+4, rupak 3+2+2, dadra 3+3, keherwa 4+4); bass on sam is stronger. alphaTex time signature follows the vibhag.
7. **Techniques in alphaTex:** slide, vibrato, bend, grace as note effects (verify names on the pinned version).
8. **Saraga check (research only):** `scripts/eval_tonic_saraga.py` reads Saraga tonic annotations from `data/saraga/` (never committed) and prints cents error.

## Tests / done when
- [ ] Synthetic f0 tests: steady note → 1 note; glide C→D in 200 ms → slide; 6 Hz ±60 cents wobble → vibrato; Sa recovered within 20 cents on a synthetic drone + melody.
- [ ] Sa-capo picks capo 2 for Sa = F# (E string + 2), capo 0 for Sa = D or A.
- [ ] Drone regions appear on a bhajan/classical track and not on a Western pop track.
- [ ] Glides in the tab are on one string (metric "% glides as slides" works on the golden data).
- [ ] 5 Indian songs arranged at levels 1 and 3; notes on each in `results/06-indian-music/listening-notes.md` (what sounds right, what does not).
- [ ] Sa error on the 2 Saraga tracks recorded.

## Licence notes
Saraga is CC BY-NC-SA: keep it in `data/saraga/` (gitignored), never in the Docker image, report numbers only. Film songs: metrics only, no audio or full tabs in the repo or paper.

## Risks and cuts
- Gamak thresholds need tuning per singer; expose them in config and tune on 2 songs only.
- Cut order inside the day: tala vibhag bar lines → bends → grace notes. Never cut Sa-capo and drone mode.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md and docs/plan/stages/06-indian-music.md.
Plan the Indian-music module: Sa estimation from the f0 histogram plus drone/bass evidence, Sa-aligned capo
as a prior in capo search, drone mode from low chord confidence, raga pitch-class filter for accompaniment,
f0 segmentation into notes + slide/vibrato/bend/grace, and tala regrouping. Write synthetic-f0 tests first.
Saraga data stays in data/saraga and must never be committed or copied into Docker.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/06-indian-music/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
