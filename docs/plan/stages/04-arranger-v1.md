# Day 4 · Arranger v1 (melody + bass) and alphaTex

**Branch:** `feat/arranger-v1` · **Session:** `claude -n arranger-v1` · **Depends on:** days 2, 3

## Goal
`arrange(leadsheet, profile, level=3, capo=0) -> TabIR` for melody + bass with Viterbi, then `render_alphatex(tab)` and a static page that shows it in alphaTab with playback.

## Interfaces
```python
# arrange/events.py
def build_events(ls: LeadSheet, level_cfg) -> list[Event]   # one Event per slot where melody/bass/chord starts
# Event: slot, dur_slots, dt_s, melody_midi|None, ornament, chord (pcs, root, bass_pc, conf), bass_midi|None, section, beat_pos

# arrange/candidates.py
def candidates(ev: Event, profile, level_cfg, capo, texture) -> list[Candidate]   # Candidate: notes, fingering, c_phys, c_music

# arrange/viterbi.py
def viterbi(cands: list[list[Candidate]], trans_cost: Callable, ...) -> tuple[list[int], float]
# arrange/arranger.py
def arrange(ls, profile, level, options) -> TabIR
# render/alphatex.py
def render_alphatex(tab: TabIR, title: str = "") -> str
```

## Files to create
`src/tartal/arrange/{events,candidates,viterbi,arranger}.py`, `src/tartal/render/alphatex.py`, `tools/viewer/index.html` (alphaTab from a pinned CDN version, loads `?file=` or a pasted alphaTex), CLI `tartal arrange` and `tartal render --html`, tests.

## Steps
1. **Events:** merge melody, bass and chord onsets into one list on the slot grid; `dt_s` = time to next event (from beat times). Drop ornaments for now.
2. **Candidates per event:** for the melody pitch, every (string, fret) with `tuning[s] + capo + fret == midi` and fret within level. Transpose melody by ±12 if it has no position (cost `w_melody_octave`). Add bass options: (a) none, (b) detected bass or chord root on a lower string, open string preferred, only on beat positions allowed by the texture (beat 1 for level 1, beats 1 and 3 for level 2, every beat for 4). Each combination → hand rules → drop failures → compute `c_phys` and `c_music` (missing melody = big cost; octave shift = medium; missing bass on downbeat = small). Cap K at 150 by lowest local cost. If an event ends with zero candidates, add a "rest/hold" candidate with high music cost so the path never breaks.
3. **Transition cost:** `c_move(prev, cur, dt)` weighted by `w.move`, plus a tiny same-string bonus for legato.
4. **Viterbi:** vectorised NumPy: for each step build the K_prev × K_cur cost matrix (precompute candidate positions as arrays so move costs are array maths), keep argmin back-pointers. Expect T ≈ 1000, K ≤ 150 → under 1 s. Add Numba only if profiling says so.
5. **Tab IR:** group events into bars from the lead sheet beats, fill `shape`, `cost`, `summary`.
6. **alphaTex renderer:** follow 01-interfaces §5. Split durations into standard values with ties. Insert rests for gaps. First verify the exact syntax in the alphaTab playground for the pinned version and write it in a comment at the top of `alphatex.py`.
7. **Viewer:** `tools/viewer/index.html` loads alphaTab (pinned), renders tab + standard notation, play/pause, loop, speed. `tartal render tab.json --html out.html` writes a self-contained page.

## Tests / done when
- [ ] Viterbi unit test on a 3-step toy problem with known optimum; brute-force check on random small problems (T ≤ 6, K ≤ 5).
- [ ] Every note in the output passes `hand.rules.check`.
- [ ] Melody is the highest pitch in every event that has a melody note.
- [ ] Deterministic: same inputs → identical JSON.
- [ ] alphaTex golden test: `tests/golden/golden.level3.alphatex` matches; the file loads in alphaTab without errors (manual check today; automated Playwright check on day 9).
- [ ] A real song's tab plays back in the viewer and the melody is recognisable to you.
- [ ] Arrange time for a 4-minute song < 2 s on the laptop CPU.

## Licence notes
alphaTab (MPL-2.0) used unmodified from CDN/npm. Note version in THIRD_PARTY_NOTICES.

## Risks and cuts
- alphaTex syntax surprises: keep the renderer table-driven; write a tiny round-trip check (alphaTab's API can load the text and report errors in the browser console).
- K explosion with chord voicings: not today; textures arrive on day 5.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md (§1, §4, §5) and docs/plan/stages/04-arranger-v1.md.
Plan arranger v1: events on the slot grid, per-event candidates for melody + optional bass filtered by the
hand model from day 3, vectorised Viterbi with Fitts move cost as transition, Tab IR output, and an alphaTex
renderer plus tools/viewer/index.html using a pinned alphaTab version. Before writing the renderer, check the
alphaTex syntax for that version in the docs and record it in a comment. Include a brute-force Viterbi test.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/04-arranger-v1/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
