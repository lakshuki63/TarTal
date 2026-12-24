"""HTTP API bodies (01-interfaces §7). Every error is ``{"error": {"code", "message"}}``."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .common import Model
from .tab import TabIR

ErrorCode = Literal[
    "AUDIO_TOO_LONG",
    "NOT_AUDIO",
    "FILE_TOO_LARGE",
    "NO_MELODY_FOUND",
    "TIMEOUT",
    "JOB_NOT_FOUND",
    "FORBIDDEN",
    "NOT_READY",
    "INVALID_PARAMS",
    "RATE_LIMITED",
    "QUEUE_UNAVAILABLE",
    "INTERNAL",
]
JobState = Literal["queued", "running", "done", "failed"]


class ErrorInfo(Model):
    code: ErrorCode
    message: str


class ErrorResponse(Model):
    error: ErrorInfo


class JobCreated(Model):
    job_id: str
    owner_token: str


class JobStatus(Model):
    status: JobState
    stage: str | None = None  # Listen step while running
    progress: float = Field(default=0.0, ge=0, le=1)
    error: ErrorInfo | None = None


class TabResponse(Model):
    tab: TabIR
    alphatex: str


class Health(Model):
    ok: bool  # Redis answers
    version: str
    models_loaded: bool  # a worker is alive and has the models and weights
