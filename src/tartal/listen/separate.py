"""Source separation with Demucs ``htdemucs_6s`` (needs the ``models`` extra).

Audio arrives as a numpy array (never ``torchaudio.load``). Small ``segment`` keeps a 6 GB GPU
well under its limit (smoke peak 619 MB). Stems are returned mono at 44.1 kHz.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from .gpu import resolve_device

MODEL = "htdemucs_6s"
STEMS = ("drums", "bass", "other", "vocals", "guitar", "piano")
SEGMENT_S = 7.8  # htdemucs maximum; lower it (e.g. 4) on a 4 GB GPU
VERSION = f"{MODEL}@4.0.1-seg{SEGMENT_S}-shifts0"
PROVENANCE = f"{MODEL}@4.0.1"
SILENT_RMS = 0.01
OVERLAP = 0.25


def separate(
    stereo: np.ndarray,
    sr: int,
    device: str = "auto",
    on_segment: Callable[[float], None] | None = None,
) -> dict[str, np.ndarray]:
    """``on_segment(fraction done)`` runs before every segment; raising in it stops the model.

    demucs 4.0.1 has no progress callback, so this is a forward pre-hook on its sub-models.
    """
    import soxr
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    model = get_model(MODEL)
    model.eval()
    msr = int(model.samplerate)
    audio = stereo if sr == msr else soxr.resample(stereo, sr, msr)
    wav = torch.from_numpy(np.ascontiguousarray(audio.T, dtype=np.float32))
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    if on_segment is not None:
        subs = list(getattr(model, "models", [model]))
        stride = int((1 - OVERLAP) * int(msr * SEGMENT_S))
        total = len(subs) * max(1, math.ceil(wav.shape[-1] / stride))
        done = 0

        def hook(_module: object, _args: object) -> None:
            nonlocal done
            on_segment(min(1.0, done / total))
            done += 1

        for sub in subs:
            sub.register_forward_pre_hook(hook)
    with torch.no_grad():
        out = apply_model(
            model,
            ((wav - mean) / std)[None],
            device=resolve_device(device),
            segment=SEGMENT_S,
            shifts=0,
            split=True,
            overlap=OVERLAP,
            progress=False,
        )[0]
    out = out * std + mean
    stems: dict[str, np.ndarray] = {}
    for name, src in zip(model.sources, out, strict=True):
        y = src.mean(0).cpu().numpy().astype(np.float32)
        stems[name] = y if msr == sr else soxr.resample(y, msr, sr).astype(np.float32)
    del model, out, wav
    return stems


def rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(y, dtype=np.float64)))) if len(y) else 0.0


INSTRUMENT_STEMS = ("other", "piano", "guitar")


def instrument_source(stems: dict[str, np.ndarray]) -> str:
    """Loudest melodic non-vocal stem (solo piano lands in 'piano', not 'other')."""
    return max(INSTRUMENT_STEMS, key=lambda n: rms(stems[n]))


def melody_source(stems: dict[str, np.ndarray]) -> str:
    """Vocals, unless near-silent (an instrumental): then the loudest instrument stem."""
    return "vocals" if rms(stems["vocals"]) >= SILENT_RMS else instrument_source(stems)


def harmonic_sum(stems: dict[str, np.ndarray], include_drums: bool = True) -> np.ndarray:
    names = ["bass", "other", "guitar", "piano"] + (["drums"] if include_drums else [])
    return np.asarray(sum(stems[n] for n in names), dtype=np.float32)
