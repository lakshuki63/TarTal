"""The queue and its one task: run Listen on an upload.

    uv run --extra models huey_consumer tartal.api.tasks.huey -k thread -w 1

One worker thread, so one song uses the GPU at a time. Huey cannot kill a thread, so the progress
callback (between Listen steps and Demucs segments) raises ``JobTimeout`` once the time is up.
"""

from __future__ import annotations

import importlib.util
import threading
import time
from functools import lru_cache

import redis
from huey import RedisHuey

from tartal.listen.audio import AudioTooLarge, AudioTooLong, UnsupportedAudio
from tartal.listen.pipeline import listen
from tartal.paths import weights_dir
from tartal.schema.api import ErrorCode

from .jobs import WORKER_TTL_S, JobStore
from .logs import configure_logs, get_log
from .settings import Settings, get_settings
from .storage import Storage

huey = RedisHuey("tartal", url=get_settings().redis_url, results=False)
log = get_log()


class JobTimeout(Exception):
    pass


@lru_cache
def get_store() -> JobStore:
    s = get_settings()
    return JobStore(redis.Redis.from_url(s.redis_url, decode_responses=True), s.job_ttl_s)


def run_job(job_id: str, store: JobStore, storage: Storage, settings: Settings) -> None:
    job = store.get(job_id)
    if job is None:  # expired while queued
        storage.delete_upload(job_id)
        return
    t0 = time.monotonic()

    def on_progress(stage: str, fraction: float) -> None:
        if time.monotonic() - t0 > settings.job_timeout_s:
            raise JobTimeout(stage)
        store.running(job_id, stage, min(fraction, 0.99))  # "done" only once the file is saved

    code: ErrorCode | None = None
    timings: dict[str, float] = {}
    try:
        on_progress("audio", 0.0)
        result = listen(
            storage.upload_path(job_id),
            on_progress=on_progress,
            device=settings.device,
            mode="api",
            cache_root=storage.cache_root,
            beats_per_bar=job.options.beats_per_bar,
            indian_mode=job.options.indian_mode,  # type: ignore[arg-type]
            tala=job.options.tala,
            sam_beat=job.options.sam_beat,
        )
        timings = {t.name: round(t.seconds, 2) for t in result.timings}
        if result.leadsheet.melody.notes:
            storage.save_leadsheet(result.leadsheet, job.variant)
        else:
            code = "NO_MELODY_FOUND"
    except JobTimeout:
        code = "TIMEOUT"
    except UnsupportedAudio:
        code = "NOT_AUDIO"
    except AudioTooLong:
        code = "AUDIO_TOO_LONG"
    except AudioTooLarge:
        code = "FILE_TOO_LARGE"
    except Exception:
        log.exception("listen_crashed", job_id=job_id)
        code = "INTERNAL"
    finally:
        if settings.delete_audio:
            storage.delete_upload(job_id)
            storage.delete_stems(job.sha)
    # The status changes only after the audio is gone.
    if code is None:
        store.done(job_id)
    else:
        store.failed(job_id, code)
    log.info(
        "listen_finished",
        job_id=job_id,
        error=code,
        seconds=round(time.monotonic() - t0, 2),
        steps=timings,
    )


@huey.task()
def listen_task(job_id: str) -> None:
    s = get_settings()
    run_job(job_id, get_store(), Storage(s.api_dir), s)


def clean_up_after_crash(store: JobStore, storage: Storage, settings: Settings) -> None:
    """At worker start nothing is running: fail interrupted jobs and delete audio left behind."""
    for job_id in store.running_ids():
        store.failed(job_id, "INTERNAL")
    if not settings.delete_audio:
        return
    n = 0
    for job_id in storage.leftover_uploads():
        job = store.get(job_id)
        path = storage.uploads / job_id
        # Younger than a minute: the API may still be writing it, before the job exists.
        if (job is None and time.time() - path.stat().st_mtime > 60) or (
            job is not None and job.status != "queued"
        ):
            storage.delete_upload(job_id)
            n += 1
    for sha in storage.leftover_stems():
        storage.delete_stems(sha)
        n += 1
    if n:
        log.info("leftover_audio_deleted", items=n)


def models_ready() -> bool:
    installed = all(importlib.util.find_spec(m) for m in ("torch", "demucs", "beat_this"))
    return installed and (weights_dir() / "rmvpe.pt").is_file()


@huey.on_startup()
def start_worker() -> None:
    configure_logs()
    store, s = get_store(), get_settings()
    clean_up_after_crash(store, Storage(s.api_dir), s)

    def heartbeat() -> None:
        while True:
            try:
                store.beat(models_ready())
            except redis.RedisError as e:
                log.warning("heartbeat_failed", error=type(e).__name__)
            time.sleep(WORKER_TTL_S / 3)

    threading.Thread(target=heartbeat, daemon=True).start()
    log.info("worker_started", models_ready=models_ready())
