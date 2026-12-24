"""Uploads, limits, access, the worker's life cycle and audio deletion."""

from __future__ import annotations

import time

import pytest
import redis
from conftest import wav_bytes  # tests/api is on sys.path (rootdir/conftest import mode)

from tartal.api import tasks
from tartal.api.jobs import PREFIX
from tartal.listen.audio import AudioTooLong, UnsupportedAudio


def code(r):
    body = r.json()
    assert set(body) == {"error"} and body["error"]["message"]
    return body["error"]["code"]


# limits -------------------------------------------------------------------------------------------


def test_too_large_is_413_and_nothing_is_kept(api):
    r = api.upload(b"\0" * (20 * 2**20 + 1))
    assert (r.status_code, code(r)) == (413, "FILE_TOO_LARGE")
    assert not api.audio_left() and not api.queue


def test_too_large_without_content_length(make_api):
    api = make_api(max_upload_mb=1)
    sent = 0

    def body():
        nonlocal sent
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n\r\n'
        for _ in range(40):
            sent += 1
            yield b"\0" * 100_000

    headers = {"content-type": "multipart/form-data; boundary=b"}
    r = api.client.post("/api/jobs", content=body(), headers=headers)
    assert (r.status_code, code(r)) == (413, "FILE_TOO_LARGE")
    assert not api.audio_left()


@pytest.mark.parametrize("data", [b"", b"hello, not audio", b"#EXTM3U\n#EXTINF:1,\n/etc/passwd\n"])
def test_not_audio_is_422(api, data):
    r = api.upload(data)
    assert (r.status_code, code(r)) == (422, "NOT_AUDIO")
    assert not api.audio_left() and not api.queue


def test_too_long(api):
    r = api.upload(wav_bytes(361, sr=1000))
    assert (r.status_code, code(r)) == (422, "AUDIO_TOO_LONG")
    assert not api.audio_left()


def test_rate_limit_per_ip(make_api):
    api = make_api(rate_limit="2/hour")
    assert [api.upload().status_code for _ in range(3)] == [201, 201, 429]
    assert code(api.upload()) == "RATE_LIMITED"


@pytest.mark.parametrize(
    "form",
    [
        {"level": 9},
        {"profile": {"max_span_mm": 300}},
        {"profile": {"scale_length_mm": 100}},
        {"profile": "not json"},
        {"tala": "waltz"},
        {"tala": "dadra", "beats_per_bar": 3},
    ],
)
def test_bad_form_values(api, form):
    r = api.upload(**form)
    assert (r.status_code, code(r)) == (422, "INVALID_PARAMS")
    assert not api.audio_left() and not api.queue


def test_missing_file(api):
    assert code(api.client.post("/api/jobs", data={"level": 1})) == "INVALID_PARAMS"


# access -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", ["", "/tab", "/leadsheet", "/export"])
def test_every_job_route_needs_the_owner(api, route):
    r = api.upload()
    job_id, token = r.json()["job_id"], r.json()["owner_token"]
    api.work()
    url = f"/api/jobs/{job_id}{route}"
    assert api.client.get(url).status_code == 200  # the cookie
    api.client.cookies.clear()
    good = {"Authorization": f"Bearer {token}"}
    assert api.client.get(url, headers=good).status_code == 200
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": token}):
        r = api.client.get(url, headers=headers)
        assert (r.status_code, code(r)) == (403, "FORBIDDEN")


def test_another_jobs_token_is_refused(api):
    a, b = api.upload().json(), api.upload(wav_bytes(seed=1)).json()
    api.client.cookies.clear()
    r = api.client.get(
        f"/api/jobs/{a['job_id']}", headers={"Authorization": f"Bearer {b['owner_token']}"}
    )
    assert r.status_code == 403


def test_unknown_job(api):
    r = api.client.get("/api/jobs/00000000-0000-4000-8000-000000000000")
    assert (r.status_code, code(r)) == (404, "JOB_NOT_FOUND")
    assert api.client.get("/api/jobs/..%2f..%2fx").status_code in (404, 422)
    assert api.client.get("/api/jobs").status_code == 405  # no listing


def test_cookie_and_stored_token(api):
    r = api.upload()
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    stored = api.store.redis.hgetall(PREFIX + r.json()["job_id"])
    assert r.json()["owner_token"] not in stored.values()
    assert 0 < api.store.redis.ttl(PREFIX + r.json()["job_id"]) <= 24 * 3600


def test_cors_only_for_the_frontend(api):
    ok = api.client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = api.client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


# life cycle ---------------------------------------------------------------------------------------


def test_queued_running_done(api):
    job_id = api.upload(level=3, indian_mode="on", tala="dadra", sam_beat=2).json()["job_id"]
    url = f"/api/jobs/{job_id}"
    assert api.client.get(url).json() == {
        "status": "queued",
        "stage": None,
        "progress": 0.0,
        "error": None,
    }
    r = api.client.get(url + "/tab")
    assert (r.status_code, code(r)) == (409, "NOT_READY")

    seen = {}
    api.listen.during = lambda: seen.update(api.client.get(url).json())
    api.work()
    assert (seen["status"], seen["stage"], seen["progress"]) == ("running", "separate", 0.05)
    assert api.client.get(url).json()["status"] == "done"
    kw = api.listen.calls[0]
    assert kw["mode"] == "api"
    assert (kw["indian_mode"], kw["tala"], kw["sam_beat"]) == ("on", "dadra", 2)
    assert not api.audio_left()


def test_cache_hit_on_reupload(api):
    first = api.ready()
    r = api.upload()
    second = r.json()["job_id"]
    assert second != first and not api.queue
    assert api.client.get(f"/api/jobs/{second}").json()["status"] == "done"
    assert api.client.get(f"/api/jobs/{second}/tab").status_code == 200
    assert len(api.listen.calls) == 1 and not api.audio_left()


def test_other_listen_options_are_not_a_cache_hit(api):
    api.ready()
    api.upload(indian_mode="on")
    assert len(api.queue) == 1


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (UnsupportedAudio("x"), "NOT_AUDIO"),
        (AudioTooLong("x"), "AUDIO_TOO_LONG"),
        (RuntimeError("CUDA out of memory"), "INTERNAL"),
    ],
)
def test_failures_have_a_code_and_delete_the_audio(api, error, expected):
    api.listen.error = error
    job_id = api.ready()
    status = api.client.get(f"/api/jobs/{job_id}").json()
    assert (status["status"], status["error"]["code"]) == ("failed", expected)
    assert "CUDA" not in status["error"]["message"]
    assert code(api.client.get(f"/api/jobs/{job_id}/tab")) == expected
    assert not api.audio_left()


def test_no_melody(api):
    api.listen.no_melody = True
    job_id = api.ready()
    assert api.client.get(f"/api/jobs/{job_id}").json()["error"]["code"] == "NO_MELODY_FOUND"


def test_worker_timeout(make_api):
    api = make_api(job_timeout_s=0.05)
    api.listen.during = lambda: time.sleep(0.1)
    job_id = api.ready()
    status = api.client.get(f"/api/jobs/{job_id}").json()
    assert (status["status"], status["error"]["code"]) == ("failed", "TIMEOUT")
    assert not api.audio_left()


def test_silent_worker_is_reported_as_timeout(api):
    job_id = api.upload().json()["job_id"]
    api.store.running(job_id, "melody", 0.5)
    api.store.redis.hset(PREFIX + job_id, "updated_at", time.time() - 901)
    status = api.client.get(f"/api/jobs/{job_id}").json()
    assert (status["status"], status["error"]["code"]) == ("failed", "TIMEOUT")
    assert code(api.client.get(f"/api/jobs/{job_id}/tab")) == "TIMEOUT"


def test_job_that_expired_in_the_queue(api):
    job_id = api.upload().json()["job_id"]
    api.store.delete(job_id)
    api.work()
    assert not api.listen.calls and not api.audio_left()
    assert api.store.get(job_id) is None


def test_clean_up_after_a_crash(api):
    interrupted, waiting = (api.upload(wav_bytes(seed=k)).json()["job_id"] for k in (1, 2))
    api.store.running(interrupted, "separate", 0.1)
    stems = api.storage.cache_root / "abc" / "stems"
    stems.mkdir(parents=True)
    (stems / "bass.wav").write_bytes(b"audio")
    tasks.clean_up_after_crash(api.store, api.storage, api.settings)
    assert api.store.get(interrupted).status == "failed"
    assert api.store.get(waiting).status == "queued"
    assert [p.name for p in api.audio_left()] == [waiting]


def test_keep_audio_when_asked(make_api):
    api = make_api(delete_audio=False)
    api.ready()
    tasks.clean_up_after_crash(api.store, api.storage, api.settings)
    assert len(api.audio_left()) == 2


def test_redis_down(api, monkeypatch):
    def down(*a, **k):
        raise redis.ConnectionError

    monkeypatch.setattr(api.store.redis, "pipeline", down)
    r = api.upload()
    assert (r.status_code, code(r)) == (503, "QUEUE_UNAVAILABLE")
    assert not api.audio_left()


def test_queue_failure_removes_the_job(api, monkeypatch):
    class Full(list):
        def append(self, _):
            raise redis.ConnectionError

    from fastapi.testclient import TestClient

    from tartal.api.main import create_app

    app = create_app(api.settings, api.store, Full().append)
    api.client = TestClient(app, raise_server_exceptions=False)
    assert code(api.upload()) == "QUEUE_UNAVAILABLE"
    assert not api.audio_left() and not list(api.store.redis.scan_iter(PREFIX + "*"))


def test_health(api, monkeypatch):
    assert api.client.get("/api/health").json()["models_loaded"] is False
    api.store.beat(True)
    h = api.client.get("/api/health").json()
    assert h["ok"] is True and h["models_loaded"] is True

    def down(*a, **k):
        raise redis.ConnectionError

    monkeypatch.setattr(api.store.redis, "get", down)
    assert api.client.get("/api/health").json()["ok"] is False


def test_logs_have_no_file_names_or_tokens(api, capsys):
    r = api.upload(name="my secret song.wav")
    api.work()
    api.listen.error = RuntimeError("boom")
    api.upload(wav_bytes(seed=5), name="my secret song.wav")
    api.work()
    out = capsys.readouterr().out
    assert '"event": "listen_finished"' in out and r.json()["job_id"] in out
    assert "secret" not in out and r.json()["owner_token"] not in out


def test_the_huey_task_runs_a_job(api, monkeypatch):
    monkeypatch.setattr(tasks, "get_store", lambda: api.store)
    monkeypatch.setattr(tasks, "get_settings", lambda: api.settings)
    monkeypatch.setattr(tasks.huey, "immediate", True)
    job_id = api.upload().json()["job_id"]
    tasks.listen_task(job_id)
    assert api.store.get(job_id).status == "done"
