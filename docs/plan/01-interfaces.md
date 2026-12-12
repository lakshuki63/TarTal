# 01 · Interfaces and contracts

Every stage codes against these. Implement them as pydantic v2 models in `src/tartal/schema/`. If you change one, update this file in the same branch and bump `schema_version`.

## Conventions (apply everywhere)

| Thing | Convention |
|---|---|
| Time | seconds (float) for audio events; **slots** (int, 16th notes from the first downbeat) for musical grid |
| Pitch | MIDI number (int), plus `cents` offset (float, −50..+50) where it matters |
| Pitch class | 0 = C … 11 = B |
| Strings | **1 = high E … 6 = low E** (same as alphaTex) |
| Standard tuning (MIDI, string 1..6) | `[64, 59, 55, 50, 45, 40]` |
| Frets in tab IR | **relative to the capo** (what the player reads) |
| Frets in hand-model maths | **absolute** = `capo + fret` |
| Lengths | millimetres |
| Chord labels | Harte-style `C:maj`, `A:min7`, `N` for no chord |

## 1. Lead sheet (`leadsheet.json`)

Written by Listen (day 2), enriched by Indian features (day 6), read by Arrange. Cached by audio hash.

```json
{
  "schema_version": "1.0",
  "audio": { "sha256": "9f2c…", "duration_s": 212.4, "sr": 44100, "trimmed_to_s": 360 },
  "provenance": {
    "created_at": "2026-12-11T10:00:00Z",
    "models": { "demucs": "htdemucs_6s@4.0.1", "beats": "beat_this final0 dbn=false",
                "pitch": "rmvpe@<sha>", "chords": "chord_recognition@<commit>",
                "bass": "basic-pitch@0.4", "tartal": "0.1.0" }
  },
  "meter": { "beats_per_bar": 4, "tala": null, "sam_beat": 0 },
  "tempo_bpm": 92.1,
  "beats": [ { "i": 0, "t": 0.512, "bar": 0, "pos": 0, "downbeat": true } ],
  "grid": { "subdiv": 4, "n_slots": 3392 },
  "tonic": { "pc": 2, "hz": 146.83, "confidence": 0.81, "method": "pitch_hist+drone" },
  "key":   { "mode": "major|minor|raga|unknown", "allowed_pcs": [2,4,6,7,9,11,1], "confidence": 0.7 },
  "melody": {
    "source_by_section": { "P1": "vocals", "P2": "other" },
    "notes": [
      { "id": 0, "onset": 12.31, "offset": 12.80, "slot": 188, "dur_slots": 2,
        "midi": 62, "cents": -8, "conf": 0.93,
        "ornament": null }
    ]
  },
  "chords": [ { "start": 12.0, "end": 14.1, "slot": 184, "dur_slots": 12,
                "label": "D:maj", "root_pc": 2, "quality": "maj", "bass_pc": 2,
                "pcs": [2,6,9], "confidence": 0.74 } ],
  "bass":   [ { "onset": 12.02, "offset": 12.9, "slot": 184, "midi": 38, "conf": 0.6 } ],
  "sections": [ { "id": "P1", "label": "A", "start_slot": 0, "end_slot": 128 } ],
  "drone":  [ { "start_slot": 0, "end_slot": 512, "reason": "low_chord_conf" } ],
  "warnings": [ "vocal stem silent 40%: melody from other stem in P2" ]
}
```

`ornament` is one of:

```json
{ "type": "slide",   "to_midi": 64, "dur_slots": 1 }
{ "type": "vibrato", "depth_cents": 60, "rate_hz": 5.5 }
{ "type": "bend",    "cents": 100 }          // andolan / shruti at level 5 only
{ "type": "grace",   "from_midi": 60 }
```

Rules: `melody.notes` is monophonic and sorted by onset. `slot = round((t - beats[0].t) / beat_period * subdiv)` with a local beat period (interpolate between beats, do not assume constant tempo). Until day 6, `tala`, `drone` and ornaments may be empty.

## 2. Hand profile (`profile`)

```json
{ "max_span_mm": 100.0, "scale_length_mm": 648.0, "level": 1,
  "tuning": [64,59,55,50,45,40], "left_handed": false,
  "fitts": { "a": 0.10, "b": 0.12 } }
```

Defaults: `scale_length_mm` from `configs/guitars.yaml` (classical 650, steel-string acoustic 645, Gibson-style electric 628, Fender-style 648, 3/4 size 580). Placeholder spans for evaluation: small 80, average 100, large 120.

## 3. Arrange request

```json
{ "leadsheet_sha": "9f2c…", "profile": { … }, "level": 1,
  "options": { "capo": "auto" | 0-7, "texture": "auto" | "melody" | "melody_bass" | "arpeggio" | "fingerstyle",
               "sections": ["P3","P4"] | null, "indian_mode": "auto" | "on" | "off",
               "tala": null | "dadra" | "rupak" | "keherwa" | "teentaal",
               "use_lm": true, "k_best": 20, "seed": 0 } }
```

## 4. Tab IR (`tab.json`)

```json
{
  "schema_version": "1.0",
  "leadsheet_sha": "9f2c…",
  "profile": { … }, "level": 1, "capo": 2, "tuning": [64,59,55,50,45,40],
  "tempo_bpm": 92.1, "time_sig": [4, 4], "subdiv": 4,
  "bars": [
    { "index": 0, "section": "P1",
      "events": [
        { "slot": 0, "dur_slots": 4,
          "notes": [ { "string": 2, "fret": 3, "role": "melody", "midi": 64, "technique": null },
                     { "string": 5, "fret": 0, "role": "bass",   "midi": 47, "technique": null } ],
          "shape": { "id": "melody+open_bass", "barre": null, "fingers": 1,
                     "span_mm": 0.0, "position_fret": 3 },
          "cost": { "phys": 0.12, "music": 0.0, "move": 0.05, "lm": null } }
      ] }
  ],
  "summary": { "total_cost": 123.4, "max_span_mm": 88.2, "fast_moves": 3,
               "melody_coverage": 0.91, "chord_coverage": 0.62, "difficulty": 1.8 },
  "warnings": []
}
```

`technique` is one of `null | "slide_to" | "slide_from" | "vibrato" | "bend:<cents>" | "hammer" | "pull" | "let_ring"`. Rests are bars with gaps between events; the renderer fills them.

Clarified in stage 1 (`chore/setup`), enforced by `src/tartal/schema/tab.py`; no change to `schema_version`:
- `event.slot` is the **absolute** slot from the first downbeat (same grid as the lead sheet), not the slot within the bar.
- `note.role` is one of `"melody" | "bass" | "harmony" | "drone"`.
- `shape.barre` is the barre fret (relative to the capo) or `null`; `shape.fingers` is 0–4.
- Validation: at most one note per string in an event, and every `note.midi == tuning[string-1] + capo + fret`.
- All contract models reject unknown keys (`extra="forbid"`). In the lead sheet, `melody.notes` must be sorted by onset and monophonic (1 ms tolerance), and `offset > onset`. A chord with label `N` has `root_pc` and `bass_pc` set to `null`.

## 5. alphaTex mapping (render target)

alphaTab 1.7 changed the alphaTex parser (no more three dot-separated sections; metadata takes arguments like function calls). **Pin the alphaTab version on day 4 and verify every construct below in the alphaTab playground** (https://alphatab.net/playground) before writing the golden test. Reference: https://alphatab.net/docs/alphatex/introduction

| Tab IR | alphaTex (verify against pinned version) |
|---|---|
| title | `\title "…"` |
| tempo | `\tempo 92` |
| track | `\track ("Guitar")` and staff with tabs |
| tuning | `\tuning (E4 B3 G3 D3 A2 E2)` |
| capo | `\capo 2` (staff-level metadata; confirm the exact name in docs) |
| time signature | `\ts (4 4)` |
| note | `fret.string.duration`, e.g. `3.2.8` |
| chord (several notes on one beat) | `(3.2 0.5).8` |
| rest | `r.8` |
| bar line | `|` |
| slide / vibrato / bend / hammer | note effects in braces, e.g. `{sl}`, `{v}`, `{b (0 4)}`, `{h}` (check names in Note Properties docs) |
| section marker | `\section "P1"` |

Durations: map `dur_slots` (16ths) to the largest standard value that fits, splitting with ties if needed: 16→`1`, 8→`2`, 4→`4`, 2→`8`, 1→`16`, dotted where exact (`{d}`).

## 6. Tab LM tokens (DadaGP-compatible subset)

So a model trained on DadaGP can score our tabs, our tokenizer emits the same style for a single guitar track:

```
start  tempo:92  new_measure  note:s2:f3  note:s5:f0  wait:480  note:s1:f0  wait:240  ...  end
```

- `note:s{1-6}:f{0-24}` = 150 tokens; `wait:{ticks}` quantised to a fixed set (60, 120, 240, 360, 480, 720, 960, 1920 at 960 ticks per quarter); `new_measure`; `start`, `end`, `pad`, `unk`.
- Drop all non-guitar instruments, effects and drums when converting DadaGP. Keep one guitar track per song (prefer the clean/acoustic track, else the first).
- Frets are relative to capo (DadaGP has no capo; that is fine since shapes are what we score).
- Score = mean log-probability per token over the candidate phrase.

## 7. HTTP API (day 9)

| Method | Path | Body / query | Returns |
|---|---|---|---|
| POST | `/api/jobs` | multipart `file`, form `profile` (JSON), `level` | `{ job_id, owner_token }` (also set as httpOnly cookie) |
| GET | `/api/jobs/{id}` | | `{ status: queued|running|done|failed, stage, progress 0..1, error? }` |
| GET | `/api/jobs/{id}/tab` | `level, span, scale, capo, texture, tala, sections` | `{ tab: TabIR, alphatex: str }` (synchronous, runs Arrange from cached lead sheet) |
| GET | `/api/jobs/{id}/leadsheet` | | lead sheet (debug, owner only) |
| GET | `/api/jobs/{id}/export` | `fmt=alphatex|musicxml|gp|midi` + same params as `/tab` | file |
| POST | `/api/jobs/{id}/chat` | `{ message, current_params }` | `{ reply, new_params?, tab? }` |
| GET | `/api/health` | | `{ ok, version, models_loaded }` |

Every job route checks `owner_token`. Errors use `{ error: { code, message } }` with user-readable messages (`AUDIO_TOO_LONG`, `NOT_AUDIO`, `FILE_TOO_LARGE`, `NO_MELODY_FOUND`, `TIMEOUT`).

## 8. Cache keys

| Artefact | Key | Location |
|---|---|---|
| normalised WAV | `sha256(raw bytes)` | `data/cache/{sha}/audio.wav` (deleted after Listen in production) |
| stems | `{sha}/stems/{name}.wav` + model version | cache dir |
| each Listen step | `{sha}/{step}@{model_version}.json` or `.npz` | cache dir |
| lead sheet | `{sha}/leadsheet@{schema_version}.json` | cache dir |
| tab | not cached on disk (fast); memoise in-process by hash of request | memory |

A step reruns only if its own file is missing or its model version changed.
