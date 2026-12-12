# Stage 1 · model smoke test

- Date: 2026-12-12 05:47 UTC · git `850415f`
- OS: Windows-10-10.0.26300-SP0 · Python 3.11.9
- GPU: NVIDIA GeForce RTX 3050 6GB Laptop GPU, 6.0 GiB · torch 2.5.1+cu124 · CUDA 12.4
- demucs 4.0.1 (htdemucs_6s, segment 7.8s, shifts 0) · beat-this 1.1.0 (final0, dbn=False) · RMVPE rmvpe.pt (vendored) · chord-recognition 1.0.0 (normal vocab) · basic-pitch 0.4.0 (ONNX) · onnxruntime 1.32.0

## Songs

- `SYNTH`: 30.0 s, 44100 Hz

## Results

Peak VRAM = `torch.cuda.max_memory_allocated` during that step (ONNX/CPU steps show 0).

| Song | Model | Seconds | Peak VRAM (MB) | Output |
|---|---|---:|---:|---|
| SYNTH | Demucs htdemucs_6s | 6.9 | 619 | stems drums=0.001, bass=0.099, other=0.212, vocals=0.000, guitar=0.000, piano=0.000 |
| SYNTH | Beat This! final0 | 1.5 | 168 | 49 beats, 13 downbeats, ~96.8 bpm |
| SYNTH | RMVPE | 5.8 | 538 | other: 3001 frames, voiced 92%, median f0 565.0 Hz |
| SYNTH | Chord recogniser | 30.4 | 79 | 13 spans (4 distinct): D:maj, A:maj, B:min, G:maj, D:maj, A:maj |
| SYNTH | Basic Pitch | 2.0 | 8 | bass stem: 39 notes, MIDI 31-45 (onnx, CPU) |
