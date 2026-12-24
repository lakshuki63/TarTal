"""Owner tokens, and the guard that runs before an upload's body is read."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import ApiError
from .jobs import Job, JobStore
from .settings import Settings

FORM_OVERHEAD = 64 * 1024  # multipart boundaries and the small form fields


def cookie_name(job_id: str) -> str:
    return f"tartal_{job_id}"


def request_token(request: Request, job_id: str) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        return token.strip()
    return request.cookies.get(cookie_name(job_id))


def check_owner(request: Request, store: JobStore, job_id: str) -> Job:
    job = store.get(job_id)
    if job is None:
        raise ApiError("JOB_NOT_FOUND")
    if not job.owned_by(request_token(request, job_id)):
        raise ApiError("FORBIDDEN")
    return job


def error_response(e: ApiError) -> JSONResponse:
    return JSONResponse({"error": e.info.model_dump()}, status_code=e.status_code)


class UploadGuard:
    """Rate limit and size cap. FastAPI spools the whole form to disk before the route runs, so
    both must happen here; the bytes are counted because Content-Length may be missing or wrong."""

    def __init__(self, app: ASGIApp, settings: Settings, store: JobStore) -> None:
        self.app, self.settings, self.store = app, settings, store

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        limit = self.settings.max_upload_bytes + FORM_OVERHEAD
        try:
            length = Request(scope).headers.get("content-length", "0")
            if not length.isdecimal() or int(length) > limit:
                raise ApiError("FILE_TOO_LARGE")
            rate = self.settings.rate
            if rate is not None and scope["path"] == "/api/jobs":
                ip = (scope.get("client") or ("unknown", 0))[0]
                try:
                    allowed = await run_in_threadpool(self.store.allow_upload, ip, *rate)
                except RedisError as e:
                    raise ApiError("QUEUE_UNAVAILABLE") from e
                if not allowed:
                    raise ApiError("RATE_LIMITED")
        except ApiError as e:
            await error_response(e)(scope, receive, send)
            return
        seen = 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:
                raise ApiError("FILE_TOO_LARGE")
            return message

        await self.app(scope, counted, send)
