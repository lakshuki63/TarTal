# Stage 2 · listen pipeline timings

- Date: 2026-12-12 07:10 UTC · fresh cache · GPU RTX 3050 6 GB
- Seconds per step on the cold run; `-` = step not needed for this song.
- Peak VRAM in MB in brackets (torch allocator; Basic Pitch runs on CPU via ONNX).

| Song | Length (s) | audio | separate | beats | melody | chroma | chords | bass | fallback_notes | Cold total | Cached run |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S01 | 30.0 | 0.0 (0) | 11.6 (619) | 1.7 (168) | 5.8 (538) | 3.4 (8) | 1.8 (79) | 7.9 (8) | - | 35.5 | 0.05 |
| S02 | 30.0 | 0.1 (8) | 3.8 (619) | 2.4 (168) | 6.6 (538) | 0.6 (8) | 2.1 (79) | 5.2 (8) | 4.9 (8) | 30.6 | 0.04 |
| S03 | 29.0 | 0.1 (8) | 4.3 (619) | 1.6 (168) | 5.1 (531) | 1.2 (8) | 3.3 (78) | 4.6 (8) | 5.7 (8) | 31.4 | 0.05 |

## What came out

- **S01** (indian): 120.0 bpm, 4 beats/bar, key pc/mode 9 minor; 88 melody notes from ['vocals']; 15 chord spans (6 distinct); 79 bass notes; 2 sections AB.
  - warning: 2 melody note(s) before the first downbeat dropped
- **S02** (western): 85.7 bpm, 2 beats/bar, key pc/mode 4 minor; 98 melody notes from ['basic_pitch:piano']; 14 chord spans (4 distinct); 39 bass notes; 3 sections ABC.
  - warning: vocal stem near-silent: melody from Basic Pitch on the 'piano' stem
- **S03** (indian): 85.7 bpm, 4 beats/bar, key pc/mode 9 major; 113 melody notes from ['basic_pitch:other']; 8 chord spans (4 distinct); 51 bass notes; 2 sections AB.
  - warning: vocal stem near-silent: melody from Basic Pitch on the 'other' stem
  - warning: 1 melody note(s) before the first downbeat dropped
