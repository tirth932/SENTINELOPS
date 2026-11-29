"""arq worker. Incident graphs run here, not inside the API process."""

import asyncio

from arq.connections import RedisSettings

from app.config import get_settings
from app.logging import request_id_var, service_var, setup_logging
from app.services.runs import (
    cancel_persisted_run,
    close_checkpointer,
    execute_run,
    open_checkpointer,
    resume_run,
    sweep_stuck_runs,
)


def _bind(request_id: str) -> None:
    service_var.set("sentinelops-worker")
    if request_id:
        request_id_var.set(request_id)


async def startup(ctx: dict) -> None:
    import redis.asyncio as redis

    setup_logging()
    service_var.set("sentinelops-worker")
    ctx["redis"] = redis.from_url(get_settings().redis_url, decode_responses=True)
    ctx["active_runs"] = set()
    ctx["graph_ready"] = await open_checkpointer()
    await sweep_stuck_runs()


async def shutdown(ctx: dict) -> None:
    for run_id in list(ctx.get("active_runs") or []):
        await cancel_persisted_run(run_id, redis=ctx.get("redis"))
    client = ctx.get("redis")
    if client is not None:
        await client.aclose()
    await close_checkpointer()


async def _tracked(ctx: dict, run_id: str, request_id: str, fn) -> None:
    _bind(request_id)
    active: set[str] = ctx.setdefault("active_runs", set())
    active.add(run_id)
    try:
        await fn()
    except asyncio.CancelledError:
        await cancel_persisted_run(run_id, redis=ctx.get("redis"))
        raise
    finally:
        active.discard(run_id)


async def run_investigation(ctx: dict, run_id: str, request_id: str = "") -> None:
    await _tracked(ctx, run_id, request_id, lambda: execute_run(run_id, redis=ctx.get("redis")))


async def resume_investigation(ctx: dict, run_id: str, decision: dict, request_id: str = "") -> None:
    await _tracked(ctx, run_id, request_id, lambda: resume_run(run_id, decision, redis=ctx.get("redis")))


async def process_attachment(ctx: dict, attachment_id: str, request_id: str = "") -> None:
    from app.services.uploads import extract_attachment

    _bind(request_id)
    await extract_attachment(attachment_id, redis=ctx.get("redis"))


class WorkerSettings:
    functions = [run_investigation, resume_investigation, process_attachment]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    on_shutdown = shutdown
    job_timeout = get_settings().run_timeout_seconds
    max_jobs = 4
    max_tries = 1
