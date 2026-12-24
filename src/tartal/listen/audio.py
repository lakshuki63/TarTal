"""Load any audio file as 44.1 kHz stereo float32, plus its sha256 (the cache key).

soundfile first (wav/flac/ogg/mp3). Anything else goes through ffmpeg if it is on PATH,
with a timeout. Never ``torchaudio.load``. Long files are trimmed (research) or rejected (API).
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf
import soxr

SR = 44100
MAX_SECONDS = 360.0
MAX_BYTES = 20 * 1024 * 1024
FFMPEG_TIMEOUT_S = 120
FFPROBE_TIMEOUT_S = 20
# Uploads: containers only. Playlists (hls, concat, dash) could make ffmpeg open other files.
UPLOAD_FORMATS = "mov,mp4,m4a,matroska,webm,aac,ogg,wav,w64,mp3,flac,aiff,asf,caf,amr"
UPLOAD_INPUT = ["-protocol_whitelist", "file,pipe", "-format_whitelist", UPLOAD_FORMATS]

Mode = Literal["research", "api"]


class UnsupportedAudio(ValueError):
    """Not audio, empty, or a format this machine cannot decode."""


class AudioTooLong(ValueError):
    """Longer than the limit in API mode."""


class AudioTooLarge(ValueError):
    """Bigger than the upload limit in API mode."""


@dataclass
class Audio:
    samples: np.ndarray = field(repr=False)  # (n, 2) float32 at `sr`
    sr: int
    sha256: str
    duration_s: float  # of the original file, before trimming
    trimmed_to_s: float | None = None
    warnings: list[str] = field(default_factory=list)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def probe_duration(path: Path) -> float:
    """Duration in seconds from the header, without decoding. Raises ``UnsupportedAudio``."""
    try:
        info = sf.info(str(path))
        return float(info.frames) / float(info.samplerate)
    except Exception:  # unknown container (m4a, ...) or not audio
        ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise UnsupportedAudio(f"cannot read {path.name}; install ffmpeg for formats like m4a")
    cmd = [ffprobe, "-v", "error", *UPLOAD_INPUT, "-select_streams", "a:0"]
    cmd += ["-show_entries", "stream=codec_type:format=duration", "-of", "json", str(path)]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=FFPROBE_TIMEOUT_S, check=False)
        found = json.loads(proc.stdout or b"{}")
        if proc.returncode == 0 and found.get("streams"):
            return float(found["format"]["duration"])
    except (subprocess.TimeoutExpired, ValueError, KeyError) as e:
        raise UnsupportedAudio(f"cannot read {path.name}") from e
    raise UnsupportedAudio(f"not audio: {path.name}")


def _decode(path: Path, limit_s: float | None = None) -> tuple[np.ndarray, int]:
    """``limit_s`` (uploads): stop decoding there, whatever length the header claims."""
    try:
        with sf.SoundFile(str(path)) as f:
            sr = int(f.samplerate)
            frames = -1 if limit_s is None else int(limit_s * sr)
            return f.read(frames, dtype="float32", always_2d=True), sr
    except Exception as e:  # unknown container (m4a, ...) or not audio
        sf_error = e
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise UnsupportedAudio(
            f"cannot decode {path.name} ({sf_error}); install ffmpeg for formats like m4a"
        )
    cmd = [ffmpeg, "-v", "error", *(UPLOAD_INPUT if limit_s is not None else [])]
    cmd += ["-i", str(path), *(["-t", str(limit_s)] if limit_s is not None else [])]
    cmd += ["-f", "wav", "-acodec", "pcm_f32le"]
    cmd += ["-ar", str(SR), "-ac", "2", "pipe:1"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired as e:
        raise UnsupportedAudio(f"ffmpeg timed out on {path.name}") from e
    if proc.returncode != 0 or not proc.stdout:
        msg = proc.stderr.decode(errors="replace").strip()[:200]
        raise UnsupportedAudio(f"not audio: {path.name} ({msg})")
    y, sr = sf.read(io.BytesIO(proc.stdout), dtype="float32", always_2d=True)
    return y, int(sr)


def load_audio(
    path: Path, *, mode: Mode = "research", max_s: float = MAX_SECONDS, sha: str | None = None
) -> Audio:
    path = Path(path)
    if mode == "api" and path.stat().st_size > MAX_BYTES:
        raise AudioTooLarge(f"{path.name} is larger than {MAX_BYTES // 2**20} MB")
    y, sr = _decode(path, max_s + 1.0 if mode == "api" else None)
    if y.size == 0 or len(y) < sr // 100:
        raise UnsupportedAudio(f"{path.name} has no audio")
    duration = len(y) / sr
    warnings: list[str] = []
    trimmed: float | None = None
    if duration > max_s:
        if mode == "api":
            raise AudioTooLong(f"{path.name} is over the limit; the limit is {max_s:.0f} s")
        y = y[: int(max_s * sr)]
        trimmed = max_s
        warnings.append(f"audio trimmed from {duration:.1f} s to {max_s:.0f} s")
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    elif y.shape[1] > 2:
        y = y[:, :2]
    if sr != SR:
        y = soxr.resample(y, sr, SR)
    return Audio(
        samples=np.ascontiguousarray(y, dtype=np.float32),
        sr=SR,
        sha256=sha or sha256_file(path),
        duration_s=duration,
        trimmed_to_s=trimmed,
        warnings=warnings,
    )


def to_mono(samples: np.ndarray, sr: int, target_sr: int) -> np.ndarray:
    y = samples.mean(axis=1) if samples.ndim == 2 else samples
    if sr != target_sr:
        y = soxr.resample(y, sr, target_sr)
    return np.asarray(y, dtype=np.float32)
