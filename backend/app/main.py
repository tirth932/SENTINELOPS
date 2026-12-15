"""FastAPI application."""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.routes import router
from app.config import get_settings
from app.db import SessionLocal
from app.errors import AppError
from app.logging import (
    correlation_id_var,
    log,
    new_request_id,
    request_id_var,
    service_var,
    setup_logging,
)
from app.metrics import dec_active, inc_active, observe_http


def _migrate() -> None:
    from app.migrate import locked_upgrade

    locked_upgrade()


async def apply_migrations(attempts: int = 30, pause: float = 1.0) -> None:
    """Retry while Postgres starts, then raise. A failed migration does not boot the API."""
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            await asyncio.to_thread(_migrate)
            return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            await asyncio.sleep(pause)
    log.error("migration_failed", error_category="migration", error_type=(last_error or RuntimeError).__class__.__name__)
    if last_error is None:
        raise RuntimeError("migration_failed")
    raise last_error


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    service_var.set("sentinelops-api")
    settings = get_settings()
    import os

    # Production and Vercel run `python -m app.migrate` once per deploy.
    # Development Compose still migrates on process start so a local database can boot.
    startup_migrations = (
        settings.app_env != "production"
        and not os.environ.get("VERCEL")
        and os.environ.get("SENTINELOPS_STARTUP_MIGRATIONS", "1") != "0"
    )
    if startup_migrations:
        await apply_migrations()
    import redis.asyncio as redis
    from arq import create_pool
    from arq.connections import RedisSettings

    app.state.redis = None
    app.state.arq = None
    client = None
    try:
        client = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
        )
        await client.ping()
        app.state.redis = client
        app.state.arq = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    except Exception as exc:  # noqa: BLE001 — the API can serve with a process-local limit
        log.warning("redis_unavailable", error_category="redis", error_type=exc.__class__.__name__)
        if app.state.redis is None and client is not None:
            await client.aclose()
    if app.state.arq is None:
        # Opening the checkpointer here wakes Neon before the first request is served.
        # With no queue, recovery cannot execute a queued run; continuation does that.
        log.warning("queue_unavailable", error_category="redis", reason="continuation")
    else:
        try:
            from app.services.runs import close_checkpointer, recover_stuck_runs

            await recover_stuck_runs(app.state.arq)
            await close_checkpointer()
        except Exception as exc:  # noqa: BLE001 — a recovery failure must not stop the API
            log.warning("recovery_failed", error_category="worker", error_type=exc.__class__.__name__)
    if settings.seed_demo and settings.app_env != "production":
        from app.seed import seed

        async with SessionLocal() as session:
            await seed(session)
    elif settings.seed_demo:
        log.warning("seed_skipped", reason="SEED_DEMO is ignored when APP_ENV=production")
    _setup_telemetry(app)
    yield
    if app.state.arq is not None:
        await app.state.arq.aclose()
    if app.state.redis is not None:
        await app.state.redis.aclose()


def _setup_telemetry(app: FastAPI) -> None:
    settings = get_settings()
    if not settings.otel_enabled:
        return
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app)
    except Exception as exc:  # noqa: BLE001
        log.warning("otel_disabled", error=str(exc))


app = FastAPI(title="SentinelOps API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.middleware("http")
async def request_ids(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or new_request_id()
    correlation_id = request.headers.get("x-correlation-id") or request_id
    token = request_id_var.set(request_id)
    correlation_token = correlation_id_var.set(correlation_id)
    service_var.set("sentinelops-api")
    started = time.perf_counter()
    status_code = 500
    inc_active()
    response = None
    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception:
        observe_http(status_code, time.perf_counter() - started)
        raise
    else:
        observe_http(status_code, time.perf_counter() - started)
    finally:
        dec_active()
        request_id_var.reset(token)
        correlation_id_var.reset(correlation_token)
    response.headers["x-request-id"] = request_id
    response.headers["x-correlation-id"] = correlation_id
    return response


def _envelope(code: str, message: str, request: Request, details: object | None = None) -> dict:
    body: dict = {"error": {"code": code, "message": message, "request_id": request_id_var.get()}}
    if details is not None:
        body["error"]["details"] = details
    return body


@app.exception_handler(AppError)
async def app_error(request: Request, exc: AppError):
    headers = {}
    retry_after = getattr(exc, "retry_after", None)
    if retry_after:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(_envelope(exc.code, exc.message, request), status_code=exc.status, headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(_envelope("invalid_request", "Request validation failed.", request, exc.errors()), status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled", error_category="internal", path=request.url.path)
    return JSONResponse(_envelope("internal_error", "The request failed.", request), status_code=500)
