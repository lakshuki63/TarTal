"""Upload-only checks in listen/audio.py, and the Demucs segment hook."""

from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from tartal.listen import separate
from tartal.listen.audio import AudioTooLong, UnsupportedAudio, load_audio, probe_duration

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffmpeg not installed")


@pytest.fixture
def wav(tmp_path):
    p = tmp_path / "a.wav"
    sf.write(str(p), np.zeros(8000 * 3, np.float32), 8000)
    return p


def test_probe_wav(wav):
    assert probe_duration(wav) == pytest.approx(3.0)


@needs_ffmpeg
def test_probe_and_load_m4a(wav, tmp_path):
    m4a = tmp_path / "upload"  # uploads have no extension
    subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "mp4", str(m4a)], check=True)
    assert probe_duration(m4a) == pytest.approx(3.0, abs=0.1)
    assert load_audio(m4a, mode="api").duration_s == pytest.approx(3.0, abs=0.1)
    with pytest.raises(AudioTooLong):
        load_audio(m4a, mode="api", max_s=1.0)


@needs_ffmpeg
def test_playlists_are_refused(wav, tmp_path):
    p = tmp_path / "list.m3u8"
    p.write_text(
        f"#EXTM3U\n#EXT-X-TARGETDURATION:3\n#EXTINF:3,\n{wav.as_posix()}\n#EXT-X-ENDLIST\n"
    )
    with pytest.raises(UnsupportedAudio):
        probe_duration(p)
    with pytest.raises(UnsupportedAudio):
        load_audio(p, mode="api")


def test_api_mode_does_not_decode_past_the_limit(wav):
    with pytest.raises(AudioTooLong):
        load_audio(wav, mode="api", max_s=1.0)
    assert load_audio(wav, mode="api", max_s=5.0).duration_s == pytest.approx(3.0)


def test_segment_hook_reports_and_can_stop(monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("demucs")
    from demucs.apply import BagOfModels

    class Tiny(torch.nn.Module):
        sources = separate.STEMS
        samplerate, audio_channels, segment = 44100, 2, separate.SEGMENT_S

        def __init__(self):
            super().__init__()
            self.p = torch.nn.Parameter(torch.zeros(1))

        def forward(self, x):
            return x[:, None].repeat(1, len(self.sources), 1, 1)

    monkeypatch.setattr("demucs.pretrained.get_model", lambda _: BagOfModels([Tiny()]))
    y = np.random.default_rng(0).normal(0, 0.1, (44100 * 20, 2)).astype(np.float32)
    seen: list[float] = []
    separate.separate(y, 44100, "cpu", seen.append)
    assert seen[0] == 0.0 and seen == sorted(seen) and len(seen) == 4 and seen[-1] < 1

    class Stop(Exception):
        pass

    def stop(done: float) -> None:
        if done > 0.3:
            raise Stop

    with pytest.raises(Stop):
        separate.separate(y, 44100, "cpu", stop)
