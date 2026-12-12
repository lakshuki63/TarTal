from __future__ import annotations

import os
import time

import numpy as np
import pytest
import soundfile as sf

from tartal.listen.audio import AudioTooLong, UnsupportedAudio, load_audio, sha256_file, to_mono


def _write(path, seconds=1.0, sr=22050, channels=1):
    t = np.arange(int(seconds * sr)) / sr
    y = 0.3 * np.sin(2 * np.pi * 220 * t)
    if channels == 2:
        y = np.stack([y, y], axis=1)
    sf.write(str(path), y, sr)
    return path


def test_sha_is_stable_across_path_and_mtime(tmp_path):
    a = _write(tmp_path / "a.wav")
    b = tmp_path / "copy.wav"
    b.write_bytes(a.read_bytes())
    os.utime(b, (time.time() - 1000, time.time() - 1000))
    assert sha256_file(a) == sha256_file(b)
    assert len(sha256_file(a)) == 64


def test_sha_changes_with_content(tmp_path):
    a = _write(tmp_path / "a.wav", seconds=1.0)
    b = _write(tmp_path / "b.wav", seconds=1.1)
    assert sha256_file(a) != sha256_file(b)


def test_load_resamples_to_44k_stereo(tmp_path):
    audio = load_audio(_write(tmp_path / "a.wav", seconds=2.0, sr=22050))
    assert audio.sr == 44100
    assert audio.samples.shape[1] == 2
    assert audio.samples.dtype == np.float32
    assert audio.duration_s == pytest.approx(2.0, abs=0.01)
    assert audio.trimmed_to_s is None


def test_non_audio_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr("tartal.listen.audio.shutil.which", lambda _: None)
    bad = tmp_path / "notes.mp3"
    bad.write_text("this is not audio")
    with pytest.raises(UnsupportedAudio):
        load_audio(bad)


def test_empty_audio_rejected(tmp_path):
    p = tmp_path / "empty.wav"
    sf.write(str(p), np.zeros(0), 22050)
    with pytest.raises(UnsupportedAudio):
        load_audio(p)


def test_long_audio_trimmed_in_research_mode(tmp_path):
    p = _write(tmp_path / "long.wav", seconds=3.0, sr=8000)
    audio = load_audio(p, max_s=2.0)
    assert audio.trimmed_to_s == 2.0
    assert audio.duration_s == pytest.approx(3.0, abs=0.01)
    assert len(audio.samples) == pytest.approx(2.0 * 44100, abs=2)
    assert any("trimmed" in w for w in audio.warnings)


def test_long_audio_rejected_in_api_mode(tmp_path):
    p = _write(tmp_path / "long.wav", seconds=3.0, sr=8000)
    with pytest.raises(AudioTooLong):
        load_audio(p, max_s=2.0, mode="api")


def test_to_mono_resamples(tmp_path):
    audio = load_audio(_write(tmp_path / "a.wav", seconds=1.0, channels=2))
    y = to_mono(audio.samples, audio.sr, 16000)
    assert y.ndim == 1
    assert len(y) == pytest.approx(16000, abs=2)
