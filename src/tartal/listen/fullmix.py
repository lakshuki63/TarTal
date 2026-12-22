"""Basic Pitch on the full mix: input of the naive transcribe-then-tab baseline (not of Listen).

Cached next to the song's other steps as ``{sha}/fullmix_notes@{version}.npz``; the lead sheet and
its cache key do not depend on it.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np

from . import bass
from .cache import Cache

STEP = "fullmix_notes"


def cached_fullmix_notes(sha: str, cache_root: Path | None = None) -> np.ndarray | None:
    """(N, 4) onset s, offset s, MIDI, amplitude, or None if this song was not transcribed yet."""
    path = Cache(sha, cache_root).path(STEP, bass.VERSION, "npz")
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as z:
        return np.asarray(z["notes"])


def fullmix_notes(
    audio: Path,
    cache_root: Path | None = None,
    transcribe: Callable[[Path], dict[str, np.ndarray]] = bass.transcribe,
) -> tuple[str, np.ndarray]:
    """(audio sha256, note events) of the whole mix, transcribed once and cached."""
    from .audio import load_audio, sha256_file

    sha = sha256_file(audio)

    def run() -> dict[str, np.ndarray]:
        import soundfile as sf

        mix = load_audio(audio, sha=sha)
        with tempfile.TemporaryDirectory(prefix="tartal-") as tmp:  # Basic Pitch reads a path
            wav = Path(tmp) / "mix.wav"
            sf.write(str(wav), mix.samples.mean(axis=1), mix.sr, subtype="FLOAT")
            return transcribe(wav)

    out = Cache(sha, cache_root).get_or_compute(STEP, bass.VERSION, run, "npz")
    return sha, np.asarray(out["notes"])
