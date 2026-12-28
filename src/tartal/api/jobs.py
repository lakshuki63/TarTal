"""Job state in Redis: one hash per job with a TTL. The owner token is stored only as a hash."""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any, cast

from tartal.schema import ErrorInfo, HandProfile, JobStatus
from tartal.schema.api import ErrorCode, JobState

from .errors import error_info

PREFIX = "tartal:job:"
WORKER_KEY = "tartal:worker"
WORKER_TTL_S = 60


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class ListenOptions:
    """What changes the lead sheet, chosen at upload."""

    indian_mode: str = "auto"
    tala: str | None = None
    sam_beat: int = 0
    beats_per_bar: int | None = None


@dataclass(frozen=True)
class Job:
    id: str
    status: JobState
    stage: str | None
    progress: float
    error: ErrorInfo | None
    updated_at: float
    token_hash: str
    sha: str
    variant: str
    profile: HandProfile
    options: ListenOptions

    def owned_by(self, token: str | None) -> bool:
        return token is not None and secrets.compare_digest(_hash(token), self.token_hash)

    def public(self, timeout_s: float) -> JobStatus:
        """What the client sees. A running job whose worker went silent is reported as TIMEOUT."""
        if self.status == "running" and time.time() - self.updated_at > timeout_s:
            return JobStatus(
                status="failed",
                stage=self.stage,
                progress=self.progress,
                error=error_info("TIMEOUT"),
            )
        return JobStatus(
            status=self.status, stage=self.stage, progress=self.progress, error=self.error
        )


class JobStore:
    def __init__(self, redis: Any, ttl_s: int) -> None:
        self.redis = redis  # decode_responses=True
        self.ttl_s = ttl_s

    def create(
        self,
        sha: str,
        variant: str,
        profile: HandProfile,
        options: ListenOptions,
        *,
        job_id: str | None = None,
        done: bool = False,
    ) -> tuple[str, str]:
        """-> (job id, owner token). ``done``: the lead sheet is already in the cache."""
        job_id, token = job_id or str(uuid.uuid4()), secrets.token_urlsafe(32)
        now = time.time()
        fields: dict[str, str | float] = {
            "status": "done" if done else "queued",
            "progress": 1.0 if done else 0.0,
            "created_at": now,
            "updated_at": now,
            "token_hash": _hash(token),
            "sha": sha,
            "variant": variant,
            "profile": profile.model_dump_json(),
            "indian_mode": options.indian_mode,
            "tala": options.tala or "",
            "sam_beat": options.sam_beat,
            "beats_per_bar": options.beats_per_bar or 0,
        }
        with self.redis.pipeline() as p:
            p.hset(PREFIX + job_id, mapping=fields)
            p.expire(PREFIX + job_id, self.ttl_s)
            p.execute()
        return job_id, token

    def get(self, job_id: str) -> Job | None:
        h: dict[str, str] = self.redis.hgetall(PREFIX + job_id)
        if "token_hash" not in h:
            return None
        code = h.get("error_code")
        return Job(
            id=job_id,
            status=cast(JobState, h["status"]),
            stage=h.get("stage"),
            progress=float(h["progress"]),
            error=error_info(cast(ErrorCode, code)) if code else None,
            updated_at=float(h["updated_at"]),
            token_hash=h["token_hash"],
            sha=h["sha"],
            variant=h["variant"],
            profile=HandProfile.model_validate_json(h["profile"]),
            options=ListenOptions(
                h["indian_mode"],
                h["tala"] or None,
                int(h["sam_beat"]),
                int(h["beats_per_bar"]) or None,
            ),
        )

    def _update(self, job_id: str, **fields: str | float) -> None:
        key = PREFIX + job_id
        if self.redis.exists(key):  # an expired job must not come back without a TTL
            self.redis.hset(key, mapping=fields | {"updated_at": time.time()})

    def running(self, job_id: str, stage: str, progress: float) -> None:
        self._update(job_id, status="running", stage=stage, progress=round(progress, 3))

    def done(self, job_id: str) -> None:
        self._update(job_id, status="done", stage="done", progress=1.0)

    def failed(self, job_id: str, code: ErrorCode) -> None:
        self._update(job_id, status="failed", error_code=code)

    def delete(self, job_id: str) -> None:
        self.redis.delete(PREFIX + job_id)

    def running_ids(self) -> list[str]:
        keys = self.redis.scan_iter(match=PREFIX + "*")
        return [k.removeprefix(PREFIX) for k in keys if self.redis.hget(k, "status") == "running"]

    # worker heartbeat -------------------------------------------------------------------------

    def beat(self, models_ready: bool) -> None:
        self.redis.set(WORKER_KEY, int(models_ready), ex=WORKER_TTL_S)

    def worker_ready(self) -> bool:
        return bool(self.redis.get(WORKER_KEY) == "1")

    # uploads per IP, chat messages per job ----------------------------------------------------

    def allow_upload(self, ip: str, limit: int, period_s: int) -> bool:
        """The IP itself is not stored."""
        return self._allow(f"tartal:rate:{_hash(ip)[:24]}", limit, period_s)

    def allow_chat(self, job_id: str, limit: int, period_s: int) -> bool:
        return self._allow(f"tartal:chat:{job_id}", limit, period_s)

    def _allow(self, prefix: str, limit: int, period_s: int) -> bool:
        """Fixed window counter."""
        key = f"{prefix}:{int(time.time() // period_s)}"
        with self.redis.pipeline() as p:
            p.incr(key)
            p.expire(key, period_s)
            count = p.execute()[0]
        return int(count) <= limit
