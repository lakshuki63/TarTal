"""HTTP API bodies (01-interfaces §7). Every error is ``{"error": {"code", "message"}}``."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .common import Capo, Level, Model
from .profile import SectionOverride, Texture
from .tab import TabIR

SPAN_MM = (60.0, 150.0)
SCALE_MM = (540.0, 680.0)
MAX_MESSAGE = 500  # characters of one chat message
MAX_REPLY = 2000
MAX_HISTORY = 6  # earlier messages the page may send along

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
    "CHAT_UNAVAILABLE",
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


class ChatParams(Model):
    """The settings of a tab, as the page holds them. ``parts``: sections that differ."""

    level: Level
    span: float = Field(ge=SPAN_MM[0], le=SPAN_MM[1])
    scale: float = Field(ge=SCALE_MM[0], le=SCALE_MM[1])
    capo: Literal["auto"] | Capo = "auto"
    texture: Texture = "auto"
    parts: dict[str, SectionOverride] = Field(default_factory=dict, max_length=200)

    def level_of(self, section: str | None) -> int:
        part = self.parts.get(section or "")
        return (part.level if part else None) or self.level


class ChatTurn(Model):
    message: str = Field(max_length=MAX_MESSAGE)
    reply: str = Field(max_length=MAX_REPLY)


class ChatRequest(Model):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)
    current_params: ChatParams
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY)  # oldest first


class ChatReply(Model):
    """``new_params``, ``tab`` and ``alphatex`` are set when the agent changed the settings."""

    reply: str
    new_params: ChatParams | None = None
    tab: TabIR | None = None
    alphatex: str | None = None


class Health(Model):
    ok: bool  # Redis answers
    version: str
    models_loaded: bool  # a worker is alive and has the models and weights
    chat: bool = False  # a language model is set up for the chat
