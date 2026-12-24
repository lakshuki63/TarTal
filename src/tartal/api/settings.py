"""Backend settings, from environment variables (``TARTAL_*``, ``REDIS_URL``) or ``.env``."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tartal.paths import data_dir

_PERIODS = {"minute": 60, "hour": 3600, "day": 86400}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TARTAL_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Listen itself refuses more than 20 MB / 6 min in API mode, so these can only be lowered.
    max_upload_mb: int = Field(default=20, ge=1, le=20)
    max_duration_s: float = Field(default=360, gt=0, le=360)
    job_timeout_s: float = Field(default=900, gt=0)
    job_ttl_s: int = Field(default=24 * 3600, gt=0)
    # Uploads, step cache and lead sheets. Never the research cache (data/cache): the API deletes
    # stems after Listen.
    api_dir: Path = Field(default_factory=lambda: data_dir() / "api")
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("REDIS_URL", "TARTAL_REDIS_URL"),
    )
    use_lm: bool = False  # stays false until DadaGP terms allow commercial use
    device: Literal["auto", "cpu", "cuda"] = "auto"
    delete_audio: bool = True
    rate_limit: str = "5/hour"  # uploads per IP; "off" disables it
    cors_origin: str = "http://localhost:3000"
    cookie_secure: bool = False  # true behind HTTPS

    @field_validator("rate_limit")
    @classmethod
    def _rate(cls, v: str) -> str:
        if v != "off" and not re.fullmatch(rf"[1-9]\d*/({'|'.join(_PERIODS)})", v):
            raise ValueError("rate_limit must look like '5/hour' (minute, hour, day) or be 'off'")
        return v

    @property
    def rate(self) -> tuple[int, int] | None:
        """(uploads, seconds), or None when off."""
        if self.rate_limit == "off":
            return None
        n, period = self.rate_limit.split("/")
        return int(n), _PERIODS[period]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 2**20


@lru_cache
def get_settings() -> Settings:
    return Settings()
