"""API under test: fakeredis, a temp data folder, and Listen replaced by a fake. CPU, no weights."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import fakeredis
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from tartal.api import tasks
from tartal.api.jobs import JobStore
from tartal.api.main import create_app
from tartal.api.settings import Settings
from tartal.api.storage import Storage
from tartal.listen.audio import sha256_file
from tartal.listen.gpu import StepTiming
from tartal.listen.pipeline import ListenResult
from tartal.schema import LeadSheet

GOLDEN = Path(__file__).parents[1] / "golden" / "golden.leadsheet.json"


def wav_bytes(seconds: float = 1.0, sr: int = 8000, seed: int = 0) -> bytes:
    y = np.random.default_rng(seed).uniform(-0.1, 0.1, int(seconds * sr)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV", subtype="PCM_U8")
    return buf.getvalue()


class FakeListen:
    """Leaves stems behind like the real one, reports progress, returns the golden lead sheet."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.no_melody = False
        self.during: Any = None  # called between two progress reports

    def __call__(self, path, *, on_progress, cache_root, **kw):
        self.calls.append(kw)
        sha = sha256_file(path)  # fails if the upload is not there
        stems = cache_root / sha / "stems"
        stems.mkdir(parents=True, exist_ok=True)
        (stems / "vocals.wav").write_bytes(b"audio")
        on_progress("separate", 0.05)
        if self.during:
            self.during()
        if self.error:
            raise self.error
        on_progress("beats", 0.35)
        ls = LeadSheet.model_validate_json(GOLDEN.read_text(encoding="utf-8"))
        ls.audio.sha256 = sha
        if self.no_melody:
            ls.melody.notes = []
        return ListenResult(ls, cache_root / sha / "x.json", [StepTiming("separate", 1.0)])


@dataclass
class Api:
    client: TestClient
    store: JobStore
    storage: Storage
    settings: Settings
    listen: FakeListen
    queue: list[str] = field(default_factory=list)

    def upload(self, data: bytes | None = None, name: str = "my secret song.wav", **form: Any):
        form = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in form.items()}
        body = wav_bytes() if data is None else data
        return self.client.post("/api/jobs", files={"file": (name, body)}, data=form)

    def work(self) -> None:
        """Run the queued jobs, as the Huey worker would."""
        while self.queue:
            tasks.run_job(self.queue.pop(0), self.store, self.storage, self.settings)

    def ready(self, **form: Any) -> str:
        r = self.upload(**form)
        assert r.status_code == 201, r.text
        self.work()
        return r.json()["job_id"]

    def audio_left(self) -> list[Path]:
        stems = self.storage.root.rglob("stems/*")
        uploads = self.storage.uploads.glob("*")
        return [*uploads, *stems]


@pytest.fixture
def make_api(tmp_path, monkeypatch):
    def make(**kw: Any) -> Api:
        kw = {"rate_limit": "off", "api_dir": tmp_path / "api"} | kw
        settings = Settings(_env_file=None, **kw)
        redis = fakeredis.FakeRedis(decode_responses=True)
        store = JobStore(redis, settings.job_ttl_s)
        listen = FakeListen()
        monkeypatch.setattr(tasks, "listen", listen)
        queue: list[str] = []
        app = create_app(settings, store, queue.append)
        client = TestClient(app, raise_server_exceptions=False)
        return Api(client, store, Storage(settings.api_dir), settings, listen, queue)

    return make


@pytest.fixture
def api(make_api):
    return make_api()
