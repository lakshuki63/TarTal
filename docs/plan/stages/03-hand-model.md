# Day 3 · Hand model

**Branch:** `feat/hand-model` · **Session:** `claude -n hand-model` · **Depends on:** day 1 (schema). Independent of day 2, so it can start even if Listen is unfinished.

## Goal
Pure-Python, fully unit-tested physics: fret positions in mm, finger counting with barres, hard rules, soft costs, Fitts move cost, and a chord-shape library. This is contribution 1 of the paper, so tests double as evidence.

## Interfaces
```python
# hand/geometry.py
def fret_pos_mm(n: float, L: float) -> float              # d(n) = L * (1 - 2**(-n/12))
def span_mm(abs_frets: Iterable[int], L: float) -> float  # over fretted notes only (fret > 0); 0 if <2 fretted
def fret_width_mm(n: int, L: float) -> float              # d(n+1) - d(n)

# hand/fingering.py
@dataclass(frozen=True)
class Fingering: fingers: int; barre: tuple[int, int, int] | None  # (abs_fret, low_string, high_string)
                 position: int | None                               # abs fret of index finger, None if all open
def finger(notes: Sequence[tuple[int, int]], capo: int) -> Fingering   # notes = (string, fret_rel)

# hand/rules.py
def check(notes, capo, profile, level_cfg) -> list[str]   # empty list = passes; else reasons

# hand/costs.py
def c_phys(notes, capo, profile, level_cfg) -> float
def c_move(prev, cur, dt_s, capo, profile) -> float
def c_music(notes, event_ctx, level_cfg) -> float          # melody/chord/bass terms (used by day 4)

# hand/shapes.py
def load_shapes(dir) -> list[Shape]; def voicings(chord_pcs, root_pc, melody_midi, tuning, capo, level_cfg) -> list[Voicing]
```

## Files to create
`src/tartal/hand/{geometry,fingering,rules,costs,fitts,shapes}.py`, `configs/levels.yaml`, `configs/guitars.yaml`, `configs/shapes/{open,barre_e,barre_a,triads,power}.yaml`, `tests/unit/hand/test_*.py`.

## Steps
1. **Geometry** with the brief's numbers as tests.
2. **Fingering:** fretted notes = fret > 0. Barre if at the lowest fretted absolute fret there are ≥ 2 notes and no played string between them is below that fret. With a barre, fingers = 1 + fretted notes above the barre fret; without, fingers = number of fretted notes. Partial barre = covers 2–4 strings; full = 5–6.
3. **Hard rules** (each returns a reason string): `span_mm > max_span_mm`; `fingers > level.max_fingers`; barre when `level.barre == "none"`, full barre when `"partial"`; two notes on one string; any abs fret above `level.max_fret` (relative to capo, measured as `fret_rel`); melody not the highest sounding pitch.
4. **Soft costs** (`c_phys`): `stretch = span/max_span`, squared; `+ w_fingers * fingers/4`; `+ w_barre * [barre]`; `+ w_pos * position/12`; `− w_open * open_strings_used`. All weights from `levels.yaml`.
5. **Fitts move** (`c_move`): hand position = index-finger abs fret (or previous position if the event is all open strings, which also gives free time to move). `D = |d(p2) − d(p1)|`, `W = fret_width_mm(p2)`, `MT = a + b·log2(1 + D/W)`. Cost = `max(0, MT − dt)/dt + 0.01·D`. Defaults a = 0.10 s, b = 0.12 s/bit; later fit from your own timed moves (`scripts/fit_fitts.py` reads a CSV of D, W, time).
6. **Shape library:** YAML entries `{name, quality, root_string, frets: [s1..s6 or x], movable: bool}`; generate movable shapes at every root position; `voicings()` returns shapes that contain the chord's pcs (root required, fifth optional), filtered so the melody note can sit on top (either already in the shape on the top string used, or added on a higher string without breaking rules).
7. `levels.yaml` from the brief's table, plus weights and texture names:
```yaml
1: {max_fret: 5,  max_fingers: 3, barre: none,    texture: melody_open_bass, subdiv_min: 2, ornaments: false,
    w: {phys: 1.0, stretch: 2.0, fingers: 0.6, barre: 5.0, pos: 1.0, open: 0.4, move: 1.5, melody: 3.0, chord: 0.3, bass: 0.5, lm: 0.0}}
3: {max_fret: 9,  max_fingers: 4, barre: partial, texture: arpeggio, ...}
5: {max_fret: 15, max_fingers: 4, barre: full,    texture: fingerstyle, ornaments: true, ...}
```

## Tests / done when
- [ ] `span_mm([1,5], 650) ≈ 126.6`, `span_mm([12,16], 650) ≈ 67.0`, `span_mm([1,5], 600) ≈ 116.8` (±0.1).
- [ ] F major full barre (`1 1 2 3 3 1`, strings 1→6) fails level 1 (barre) and passes level 4 for a 100 mm hand.
- [ ] Open C (`0 1 0 2 3 x`) passes level 1 with 3 fingers, no barre.
- [ ] Same fret-pattern shape fails at frets 1–5 and passes at 12–16 for an 80 mm hand (the core mm-vs-frets claim).
- [ ] Capo test: frets rel 2–6 with capo 3 measured on abs 5–9.
- [ ] Fitts: zero cost for zero move; cost grows with D and as dt shrinks; open-string event lets the hand move for free.
- [ ] Property test (hypothesis): span is non-negative, monotone in fret distance, shrinks up the neck.
- [ ] Coverage of `hand/` ≥ 90 %.

## Licence notes
All own code. Chord shapes are generic music knowledge; write the YAML yourself.

## Risks and cuts
- Finger rules get complicated (finger order, stretches between fingers 1–4): keep the simple count + span model; mention as limitation.
- Cut: `fit_fitts.py` can wait; defaults are fine for the benchmark if stated in the paper.

## Kickoff prompt
```
Read CLAUDE.md, docs/plan/01-interfaces.md (§2 profile, conventions) and docs/plan/stages/03-hand-model.md.
Plan the hand model as pure functions with no I/O except loading YAML configs. Strings are 1=high E..6=low E,
frets in inputs are relative to capo and every mm calculation uses abs fret = capo + fret.
Write the tests listed under "Done when" first (TDD), then implement geometry, fingering, rules, costs,
Fitts move cost and the shape library, plus configs/levels.yaml and configs/guitars.yaml.
```


## Record when finishing (`/finish-task` does this)
- Results folder: `results/03-hand-model/` with `summary.md` (what was run, numbers, what looked wrong) plus any small CSV/PNG/log named in **Done when**. No audio, weights or copyrighted tabs.
- `docs/progress/TASKS.md`: tick this stage's items.
- `docs/progress/DONE.md`: in-depth entry (what was built, files, tests, results, deviations from this spec, PR link).
- `docs/progress/CONTEXT.md`: update the module map, interfaces, how to run, gotchas, and "notes for the next stage".
- `docs/progress/DECISIONS.md` / `BLOCKERS.md`: any decision made or anything waiting on someone.
