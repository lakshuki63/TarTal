"""JSON logs on stdout. Log job ids, stages and durations: never file names, tokens or audio."""

from __future__ import annotations

from typing import Any

import structlog


def configure_logs() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    )


def get_log() -> Any:
    return structlog.get_logger()
