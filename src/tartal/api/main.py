"""FastAPI app (01-interfaces §7).

    uv run uvicorn tartal.api.main:app --reload

Uploads are queued for the Huey worker (``tasks.py``); tabs are arranged here from the cached lead
sheet, one at a time (the arranger is CPU-bound Python) and memoised.
"""

from __future__ import annotations

import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio
from fastapi import Depends, FastAPI, File, Form, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException as StarletteHTTPException

from tartal import __version__
from tartal.agent import agent, llm
from tartal.arrange.arranger import arrange
from tartal.listen.audio import UnsupportedAudio, probe_duration, sha256_file
from tartal.listen.pipeline import ModelBackend, model_versions
from tartal.render.alphatex import render_alphatex
from tartal.render.midi import render_midi
from tartal.schema import (
    ArrangeOptions,
    ChatParams,
    ChatReply,
    ChatRequest,
    HandProfile,
    Health,
    JobCreated,
    JobStatus,
    LeadSheet,
    SectionOverride,
    TabIR,
    TabResponse,
)
from tartal.schema.api import SCALE_MM, SPAN_MM
from tartal.schema.profile import Tala, Texture

from . import tasks
from .errors import ApiError
from .jobs import Job, JobStore, ListenOptions
from .logs import configure_logs, get_log
from .security import UploadGuard, check_owner, cookie_name, error_response
from .settings import Settings, get_settings
from .storage import Storage, variant_key

MEMO_SIZE = 128
CHUNK = 1 << 20
log = get_log()


@dataclass(frozen=True)
class Arranged:
    tab: TabIR
    alphatex: str
    body: bytes  # the /tab response, serialised once


class Memo:
    """Small LRU of finished tabs, only touched while holding the arrange limiter or read-only."""

    def __init__(self, size: int = MEMO_SIZE) -> None:
        self.size = size
        self.items: OrderedDict[tuple[str, ...], Arranged] = OrderedDict()

    def get(self, key: tuple[str, ...]) -> Arranged | None:
        hit = self.items.get(key)
        if hit is not None:
            self.items.move_to_end(key)
        return hit

    def put(self, key: tuple[str, ...], value: Arranged) -> None:
        self.items[key] = value
        while len(self.items) > self.size:
            self.items.popitem(last=False)


def _in_range(profile: HandProfile) -> HandProfile:
    for name, value, (lo, hi) in (
        ("Hand span", profile.max_span_mm, SPAN_MM),
        ("Scale length", profile.scale_length_mm, SCALE_MM),
    ):
        if not lo <= value <= hi:
            raise ApiError("INVALID_PARAMS", f"{name} must be between {lo:.0f} and {hi:.0f} mm.")
    return profile


@dataclass(frozen=True)
class TabParams:
    """Query of /tab and /export. Anything left out comes from the upload's profile."""

    level: Annotated[int | None, Query(ge=1, le=5)] = None
    span: Annotated[float | None, Query(ge=SPAN_MM[0], le=SPAN_MM[1])] = None
    scale: Annotated[float | None, Query(ge=SCALE_MM[0], le=SCALE_MM[1])] = None
    capo: Annotated[str, Query(pattern="^(auto|[0-7])$")] = "auto"
    texture: Annotated[Texture, Query()] = "auto"
    tala: Annotated[Tala | None, Query()] = None
    sections: Annotated[str | None, Query(description="comma-separated ids, e.g. P3,P4")] = None
    parts: Annotated[
        str | None,
        Query(
            max_length=4000,
            description="parts that differ from the song, as id:level:texture with either left "
            "empty, e.g. P3:2:,P4:2:melody",
        ),
    ] = None

    @classmethod
    def of(cls, p: ChatParams) -> TabParams:
        parts = (f"{s}:{o.level or ''}:{o.texture or ''}" for s, o in p.parts.items())
        return cls(
            level=p.level,
            span=p.span,
            scale=p.scale,
            capo=str(p.capo),
            texture=p.texture,
            parts=",".join(parts) or None,
        )

    def overrides(self) -> dict[str, SectionOverride]:
        out = {}
        for item in self.parts.split(",") if self.parts else ():
            try:
                section, level, texture = item.split(":")
                out[section] = SectionOverride.model_validate(
                    {"level": int(level) if level else None, "texture": texture or None}
                )
            except ValueError as e:  # pydantic's ValidationError is one too
                raise ApiError("INVALID_PARAMS", "Not valid: parts.") from e
        return out

    def profile(self, base: HandProfile) -> HandProfile:
        changes = {
            "level": self.level,
            "max_span_mm": self.span,
            "scale_length_mm": self.scale,
        }
        return base.model_copy(update={k: v for k, v in changes.items() if v is not None})

    def options(self, use_lm: bool) -> ArrangeOptions:
        return ArrangeOptions(
            capo="auto" if self.capo == "auto" else int(self.capo),
            texture=self.texture,
            sections=self.sections.split(",") if self.sections else None,
            overrides=self.overrides(),
            use_lm=use_lm,
        )


def _arrange(
    storage: Storage, job: Job, profile: HandProfile, options: ArrangeOptions, tala: str | None
) -> Arranged:
    try:
        ls = storage.load_leadsheet(job.sha, job.variant)
    except FileNotFoundError as e:
        raise ApiError("JOB_NOT_FOUND") from e
    if tala is not None and tala != ls.meter.tala:
        raise ApiError("INVALID_PARAMS", "The tala is chosen when the song is uploaded.")
    known = {s.id for s in ls.sections}
    if not {*(options.sections or ()), *options.overrides} <= known:
        raise ApiError("INVALID_PARAMS", f"Unknown section. This song has {len(known)} sections.")
    t0 = time.perf_counter()
    try:
        tab = arrange(ls, profile, profile.level, options)
    except ValueError as e:
        log.warning("arrange_rejected", job_id=job.id, error=str(e))
        raise ApiError("INVALID_PARAMS") from e
    alphatex = render_alphatex(tab)
    log.info(
        "arranged",
        job_id=job.id,
        level=profile.level,
        capo=str(options.capo),
        ms=round(1000 * (time.perf_counter() - t0)),
    )
    body = TabResponse(tab=tab, alphatex=alphatex).model_dump_json().encode()
    return Arranged(tab, alphatex, body)


def _save_upload(file: UploadFile, path: Path, limit: int) -> None:
    size = 0
    with path.open("wb") as out:
        while block := file.file.read(CHUNK):
            size += len(block)
            if size > limit:
                raise ApiError("FILE_TOO_LARGE")
            out.write(block)


# Module level: FastAPI cannot resolve annotations that name locals of create_app.
def owned_job(request: Request, job_id: uuid.UUID) -> Job:
    return check_owner(request, request.app.state.store, str(job_id))


Owned = Annotated[Job, Depends(owned_job)]


def ready_job(request: Request, job: Owned) -> Job:
    if job.status == "done":
        return job
    seen = job.public(request.app.state.settings.job_timeout_s)
    raise ApiError(seen.error.code) if seen.error else ApiError("NOT_READY")


Ready = Annotated[Job, Depends(ready_job)]


def make_llm(settings: Settings) -> llm.LLM | None:
    """The configured language model; None = the chat is off."""
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    if settings.llm == "ollama":
        return llm.ollama(settings.llm_model or "qwen3:4b", settings.ollama_url)
    if settings.llm == "claude" or (settings.llm == "auto" and key):
        return llm.claude(settings.llm_model or "claude-opus-5-5", key or None)
    return None


def create_app(
    settings: Settings | None = None,
    store: JobStore | None = None,
    enqueue: Callable[[str], Any] | None = None,
    model: llm.LLM | None = None,
) -> FastAPI:
    configure_logs()
    settings = settings or get_settings()
    store = store or tasks.get_store()
    enqueue = enqueue or tasks.listen_task
    storage = Storage(settings.api_dir)
    model = model or make_llm(settings)
    memo = Memo()
    chatty = model is not None
    one_at_a_time = anyio.CapacityLimiter(1)

    app = FastAPI(title="TarTal", version=__version__)
    app.state.settings, app.state.store = settings, store
    app.add_middleware(UploadGuard, settings=settings, store=store)
    app.add_middleware(  # added last = outermost, so error responses carry CORS headers too
        CORSMiddleware,
        allow_origins=[settings.cors_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, e: ApiError) -> Response:
        return error_response(e)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError) -> Response:
        fields = sorted({str(err["loc"][-1]) for err in e.errors()})
        return error_response(ApiError("INVALID_PARAMS", f"Not valid: {', '.join(fields)}."))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, e: StarletteHTTPException) -> Response:
        if e.status_code == 404:
            return error_response(ApiError("JOB_NOT_FOUND", "There is nothing at this address."))
        err = ApiError("INVALID_PARAMS", str(e.detail))
        err.status_code = e.status_code
        return error_response(err)

    @app.exception_handler(RedisError)
    async def _redis_down(_: Request, e: RedisError) -> Response:
        log.error("redis_unavailable", error=type(e).__name__)
        return error_response(ApiError("QUEUE_UNAVAILABLE"))

    @app.exception_handler(Exception)
    async def _crash(_: Request, e: Exception) -> Response:
        log.error("request_crashed", exc_info=e)
        return error_response(ApiError("INTERNAL"))

    @app.post("/api/jobs", status_code=201)
    def create_job(
        response: Response,
        file: Annotated[UploadFile, File()],
        profile: Annotated[str | None, Form(description="HandProfile as JSON")] = None,
        level: Annotated[int | None, Form(ge=1, le=5)] = None,
        indian_mode: Annotated[Literal["auto", "on", "off"], Form()] = "auto",
        tala: Annotated[Tala | None, Form()] = None,
        sam_beat: Annotated[int, Form(ge=0)] = 0,
        beats_per_bar: Annotated[int | None, Form(ge=2, le=12)] = None,
    ) -> JobCreated:
        try:
            hand = HandProfile.model_validate_json(profile) if profile else HandProfile()
        except ValidationError as e:
            raise ApiError("INVALID_PARAMS", "The hand profile is not valid.") from e
        if level is not None:
            hand = hand.model_copy(update={"level": level})
        _in_range(hand)
        if tala is not None and beats_per_bar is not None:
            raise ApiError("INVALID_PARAMS", "Choose a tala or beats per bar, not both.")
        options = ListenOptions(indian_mode, tala, sam_beat, beats_per_bar)
        versions = model_versions(ModelBackend(), beats_per_bar, indian_mode, tala, sam_beat)
        variant = variant_key(versions)

        job_id = str(uuid.uuid4())
        path = storage.upload_path(job_id)
        queued = False
        try:
            _save_upload(file, path, settings.max_upload_bytes)
            try:
                duration = probe_duration(path)
            except UnsupportedAudio as e:
                raise ApiError("NOT_AUDIO") from e
            if duration > settings.max_duration_s:
                raise ApiError("AUDIO_TOO_LONG")
            sha = sha256_file(path)
            hit = storage.has_leadsheet(sha, variant)
            _, token = store.create(sha, variant, hand, options, job_id=job_id, done=hit)
            if not hit:
                try:
                    enqueue(job_id)
                except Exception:
                    store.delete(job_id)
                    raise
                queued = True
        finally:
            if not queued:  # rejected, failed or already analysed: the worker will not clean up
                path.unlink(missing_ok=True)
        log.info("job_created", job_id=job_id, cache_hit=hit, audio_s=round(duration, 1))
        response.set_cookie(
            cookie_name(job_id),
            token,
            max_age=settings.job_ttl_s,
            path=f"/api/jobs/{job_id}",
            httponly=True,
            secure=settings.cookie_secure,
            samesite="lax",
        )
        return JobCreated(job_id=job_id, owner_token=token)

    @app.get("/api/jobs/{job_id}")
    def job_status(job: Owned) -> JobStatus:
        return job.public(settings.job_timeout_s)

    async def arranged(job: Job, params: TabParams) -> Arranged:
        profile = params.profile(job.profile)
        options = params.options(settings.use_lm)
        key = (
            job.sha,
            job.variant,
            profile.model_dump_json(),
            options.model_dump_json(),
            params.tala or "",
        )
        if (hit := memo.get(key)) is not None:
            return hit
        async with one_at_a_time:  # waits without holding one of the server's threads
            if (hit := memo.get(key)) is not None:  # someone else just made it
                return hit
            out = await anyio.to_thread.run_sync(
                _arrange, storage, job, profile, options, params.tala
            )
            memo.put(key, out)
            return out

    @app.get("/api/jobs/{job_id}/tab", response_model=TabResponse)
    async def get_tab(job: Ready, params: Annotated[TabParams, Depends()]) -> Response:
        return Response((await arranged(job, params)).body, media_type="application/json")

    @app.get("/api/jobs/{job_id}/leadsheet")
    def get_leadsheet(job: Ready) -> LeadSheet:
        try:
            return storage.load_leadsheet(job.sha, job.variant)
        except FileNotFoundError as e:
            raise ApiError("JOB_NOT_FOUND") from e

    @app.get("/api/jobs/{job_id}/export")
    async def export(
        job: Ready,
        params: Annotated[TabParams, Depends()],
        fmt: Annotated[Literal["alphatex", "midi"], Query()] = "alphatex",
    ) -> Response:
        out = await arranged(job, params)
        if fmt == "midi":
            data, media, name = render_midi(out.tab), "audio/midi", "tab.mid"
        else:
            data, media, name = out.alphatex.encode(), "text/plain; charset=utf-8", "tab.alphatex"
        headers = {"Content-Disposition": f'attachment; filename="{name}"'}
        return Response(data, media_type=media, headers=headers)

    @app.post("/api/jobs/{job_id}/chat")
    async def chat(job: Ready, body: ChatRequest) -> ChatReply:
        if model is None:
            raise ApiError("CHAT_UNAVAILABLE", "The assistant is not set up on this server.")
        rate = settings.chat_rate
        if rate and not await anyio.to_thread.run_sync(store.allow_chat, job.id, *rate):
            raise ApiError("RATE_LIMITED", "You have sent a lot of messages. Try again later.")
        # A local model shares the GPU with Listen.
        busy = settings.llm == "ollama" and bool(await anyio.to_thread.run_sync(store.running_ids))
        if busy:
            raise ApiError("CHAT_UNAVAILABLE", "A song is being analysed. Try again after it.")
        t0 = time.perf_counter()
        ls = await anyio.to_thread.run_sync(get_leadsheet, job)

        async def tab_for(p: ChatParams) -> TabIR:
            return (await arranged(job, TabParams.of(p))).tab

        try:
            out = await agent.chat(
                model, body.message, body.history, ls, body.current_params, tab_for
            )
        except llm.LLMError as e:
            log.warning("chat_failed", job_id=job.id, error=str(e))
            raise ApiError("CHAT_UNAVAILABLE") from e
        log.info(
            "chat",
            job_id=job.id,
            tools=out.tools,
            changed=out.params is not None,
            ms=round(1000 * (time.perf_counter() - t0)),
        )
        if out.params is None:
            return ChatReply(reply=out.reply)
        new = await arranged(job, TabParams.of(out.params))
        return ChatReply(reply=out.reply, new_params=out.params, tab=new.tab, alphatex=new.alphatex)

    @app.get("/api/health")
    def health() -> Health:
        try:
            ready = store.worker_ready()
        except RedisError:
            return Health(ok=False, version=__version__, models_loaded=False, chat=chatty)
        return Health(ok=True, version=__version__, models_loaded=ready, chat=chatty)

    return app


app = create_app()
