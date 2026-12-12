# Stage 1 · model smoke test

- Date: 2026-12-12 06:37 UTC · git `b169fda`
- OS: Windows-10-10.0.26300-SP0 · Python 3.11.9
- GPU: NVIDIA GeForce RTX 3050 6GB Laptop GPU, 6.0 GiB · torch 2.5.1+cu124 · CUDA 12.4
- demucs 4.0.1 (htdemucs_6s, segment 7.8s, shifts 0) · beat-this 1.1.0 (final0, dbn=False) · RMVPE rmvpe.pt (vendored) · chord-recognition 1.0.0 (normal vocab) · basic-pitch 0.4.0 (ONNX) · onnxruntime 1.32.0

## Songs

- `S01`: 30.0 s, 44100 Hz
- `S02`: 30.0 s, 44100 Hz
- `S03`: 29.0 s, 44100 Hz

## Results

Peak VRAM = `torch.cuda.max_memory_allocated` during that step (ONNX/CPU steps show 0).

| Song | Model | Seconds | Peak VRAM (MB) | Output |
|---|---|---:|---:|---|
| S01 | Demucs htdemucs_6s | 6.9 | 619 | stems drums=0.215, bass=0.127, other=0.042, vocals=0.179, guitar=0.001, piano=0.001 |
| S01 | Beat This! final0 | 1.4 | 168 | 59 beats, 15 downbeats, ~120.0 bpm |
| S01 | RMVPE | 5.4 | 538 | vocals: 3001 frames, voiced 86%, median f0 292.9 Hz |
| S01 | Chord recogniser | 4.9 | 79 | 18 spans (7 distinct): A:min7, F:maj, A:min, C:maj, D:min7, A:min7 |
| S01 | Basic Pitch | 1.3 | 8 | bass stem: 79 notes, MIDI 29-45 (onnx, CPU) |
| S02 | Demucs htdemucs_6s | 2.3 | 619 | stems drums=0.000, bass=0.019, other=0.000, vocals=0.000, guitar=0.001, piano=0.126 |
| S02 | Beat This! final0 | 0.7 | 168 | 40 beats, 21 downbeats, ~85.7 bpm |
| S02 | RMVPE | 1.5 | 538 | mix: 3001 frames, voiced 29%, median f0 259.7 Hz |
| S02 | Chord recogniser | 0.6 | 79 | 14 spans (4 distinct): A:min, E:maj, A:min, E:maj, A:min, E:maj |
| S02 | Basic Pitch | 0.5 | 8 | bass stem: 65 notes, MIDI 36-76 (onnx, CPU) |
| S03 | Demucs htdemucs_6s | 1.9 | 619 | stems drums=0.097, bass=0.116, other=0.049, vocals=0.006, guitar=0.000, piano=0.032 |
| S03 | Beat This! final0 | 0.7 | 168 | 41 beats, 11 downbeats, ~85.7 bpm |
| S03 | RMVPE | 1.3 | 531 | other: 2903 frames, voiced 83%, median f0 494.9 Hz |
| S03 | Chord recogniser | 0.6 | 78 | 9 spans (4 distinct): A:min, A:min7, A:min, D:min, A:min, D:min |
| S03 | Basic Pitch | 0.5 | 8 | bass stem: 77 notes, MIDI 26-45 (onnx, CPU) |
