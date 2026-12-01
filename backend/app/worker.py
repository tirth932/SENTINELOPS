"""arq worker. Incident graphs run here, not inside the API process."""

import asyncio

from arq.connections import RedisSettings

from app.config import get_settings
from app.logging import request_id_var, service_var, setup_logging
from app.metrics import record_job, touch_worker
from app.services.runs import (
    close_checkpointer,
    execute_run,
    note_interruption,
    open_checkpointer,
    recover_stuck_runs,
    release_attachment,
    resume_run,
)
from app.trace import attach_traceparent, detach_traceparent


def _bind(request_id: str, traceparent: str = "") -> object | None:
    service_var.set("sentinelops-worker")
    if request_id:
        request_id_var.set(request_id)
    return attach_traceparent(traceparent)


async def startup(ctx: dict) -> None:
    import redis.asyncio as redis

    setup_logging()
    service_var.set("sentinelops-worker")
    touch_worker()
    ctx["redis"] = redis.from_url(get_settings().redis_url, decode_responses=True)
    ctx["active_runs"] = set()
    ctx["active_attachments"] = set()
    ctx["graph_ready"] = await open_checkpointer()
    from arq import create_pool

    pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    try:
        await recover_stuck_runs(pool)
    finally:
        await pool.aclose()


async def shutdown(ctx: dict) -> None:
    for run_id in list(ctx.get("active_runs") or []):
        await note_interruption(run_id, redis=ctx.get("redis"))
    attachments = list(ctx.get("active_attachments") or [])
    if attachments:
        from arq import create_pool

        try:
            pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
            try:
                for attachment_id in attachments:
                    await release_attachment(attachment_id)
                    await pool.enqueue_job(
                        "process_attachment", attachment_id, "", _job_id=f"attachment:{attachment_id}"
                    )
            finally:
                await pool.aclose()
        except Exception:  # noqa: BLE001 — shutdown still has to close Redis
            pass
    client = ctx.get("redis")
    if client is not None:
        await client.aclose()
    await close_checkpointer()


async def _tracked(ctx: dict, run_id: str, request_id: str, fn, traceparent: str = "") -> None:
    token = _bind(request_id, traceparent)
    touch_worker()
    active: set[str] = ctx.setdefault("active_runs", set())
    active.add(run_id)
    started = asyncio.get_running_loop().time()
    outcome = "completed"
    try:
        await fn()
    except asyncio.CancelledError:
        outcome = "interrupted"
        await note_interruption(run_id, redis=ctx.get("redis"))
        raise
    except Exception:
        outcome = "failed"
        raise
    finally:
        record_job(outcome, asyncio.get_running_loop().time() - started)
        active.discard(run_id)
        detach_traceparent(token)


async def run_investigation(ctx: dict, run_id: str, request_id: str = "", traceparent: str = "") -> None:
    await _tracked(ctx, run_id, request_id, lambda: execute_run(run_id, redis=ctx.get("redis")), traceparent)


async def resume_investigation(
    ctx: dict, run_id: str, decision: dict, request_id: str = "", traceparent: str = ""
) -> None:
    await _tracked(
        ctx,
        run_id,
        request_id,
        lambda: resume_run(run_id, decision, redis=ctx.get("redis")),
        traceparent,
    )


async def process_attachment(ctx: dict, attachment_id: str, request_id: str = "", traceparent: str = "") -> None:
    from app.services.uploads import extract_attachment

    token = _bind(request_id, traceparent)
    touch_worker()
    active: set[str] = ctx.setdefault("active_attachments", set())
    active.add(attachment_id)
    started = asyncio.get_running_loop().time()
    outcome = "completed"
    try:
        await extract_attachment(attachment_id, redis=ctx.get("redis"))
    except asyncio.CancelledError:
        outcome = "interrupted"
        raise
    except Exception:
        outcome = "failed"
        raise
    finally:
        record_job(outcome, asyncio.get_running_loop().time() - started)
        active.discard(attachment_id)
        detach_traceparent(token)


class WorkerSettings:
    functions = [run_investigation, resume_investigation, process_attachment]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    on_shutdown = shutdown
    job_timeout = get_settings().run_timeout_seconds
    max_jobs = 4
    max_tries = 1
