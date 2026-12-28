"""Error codes with messages a player can act on. Body: ``{"error": {"code", "message"}}``."""

from __future__ import annotations

from fastapi import HTTPException

from tartal.schema import ErrorInfo
from tartal.schema.api import ErrorCode

ERRORS: dict[ErrorCode, tuple[int, str]] = {
    "FILE_TOO_LARGE": (413, "This file is too large. The limit is 20 MB."),
    "NOT_AUDIO": (422, "We could not read this file as audio. Try an MP3, WAV, FLAC or M4A file."),
    "AUDIO_TOO_LONG": (422, "This song is longer than 6 minutes. Please upload a shorter clip."),
    "NO_MELODY_FOUND": (422, "We could not find a melody in this song. Try a clearer recording."),
    "TIMEOUT": (504, "This song took too long to process. Try a shorter clip."),
    "JOB_NOT_FOUND": (404, "This song is no longer available. Please upload it again."),
    "FORBIDDEN": (403, "You do not have access to this song."),
    "NOT_READY": (409, "This song is still being processed."),
    "INVALID_PARAMS": (422, "One of the settings is not valid."),
    "RATE_LIMITED": (429, "Too many uploads. Please try again later."),
    "QUEUE_UNAVAILABLE": (503, "The service is not available right now. Please try again soon."),
    "CHAT_UNAVAILABLE": (503, "The assistant did not answer. Please try again in a moment."),
    "INTERNAL": (500, "Something went wrong on our side. Please try again."),
}


def error_info(code: ErrorCode, message: str | None = None) -> ErrorInfo:
    return ErrorInfo(code=code, message=message or ERRORS[code][1])


class ApiError(HTTPException):
    """An HTTPException, so FastAPI lets it through when raised while the body is being read."""

    def __init__(self, code: ErrorCode, message: str | None = None) -> None:
        self.info = error_info(code, message)
        super().__init__(status_code=ERRORS[code][0], detail=self.info.message)
