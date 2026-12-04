"""arq worker. Incident graphs run here, not inside the API process."""

import asyncio

from arq.connections import RedisSettings

from app.config import get_settings
from app.logging import log, request_id_var, service_var, setup_logging
from app.metrics import record_job, touch_worker
from app.services.runs import (
    close_checkpointer,
    note_interruption,
    open_checkpointer,
    reconcile_attachments,
    recover_stuck_runs,
    release_attachment,
    requeue_attachments,
)
from app.trace import attach_traceparent, detach_traceparent

RECONCILE_INTERVAL_SECONDS = 60


def _bind(request_id: str, traceparent: str = "") -> object | None:
    service_var.set("sentinelops-worker")
    if request_id:
        request_id_var.set(request_id)
    return attach_traceparent(traceparent)


async def reconcile_until_stopped(stop: asyncio.Event, reconcile, interval: float) -> int:
    """Run attachment reconciliation until shutdown. The first pass waits one interval."""

    passes = 0
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
            return passes
        except TimeoutError:
            pass
        try:
            await reconcile()
        except Exception as exc:  # noqa: BLE001 — the next pass retries after Redis returns
            log.error(
                "attachment_reconcile_failed",
                error_category="worker",
                error_type=exc.__class__.__name__,
            )
        passes += 1
    return passes


async def _attachment_reconcile_loop(stop: asyncio.Event) -> None:
    from arq import create_pool

    async def once() -> None:
        pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        try:
            await reconcile_attachments(pool)
        finally:
            await pool.aclose()

    await reconcile_until_stopped(stop, once, RECONCILE_INTERVAL_SECONDS)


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
    ctx["reconcile_stop"] = asyncio.Event()
    ctx["reconcile_task"] = asyncio.create_task(_attachment_reconcile_loop(ctx["reconcile_stop"]))


async def shutdown(ctx: dict) -> None:
    stop = ctx.get("reconcile_stop")
    task = ctx.get("reconcile_task")
    if stop is not None:
        stop.set()
    if task is not None:
        try:
            await task
        except Exception as exc:  # noqa: BLE001 — shutdown still releases in-flight work
            log.error(
                "attachment_reconcile_stop_failed",
                error_category="worker",
                error_type=exc.__class__.__name__,
            )
    for run_id in list(ctx.get("active_runs") or []):
        await note_interruption(run_id, redis=ctx.get("redis"))
    attachments = list(ctx.get("active_attachments") or [])
    for attachment_id in attachments:
        await release_attachment(attachment_id)
    if attachments:
        from arq import create_pool

        pool = None
        try:
            pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
            failed = await requeue_attachments(pool, [str(item) for item in attachments])
            if failed:
                log.error(
                    "attachment_requeue_incomplete",
                    error_category="worker",
                    error_type="redis_unavailable",
                    count=len(failed),
                )
        except Exception as exc:  # noqa: BLE001 — shutdown still closes the worker Redis client
            log.error(
                "attachment_requeue_unavailable",
                error_category="worker",
                error_type=exc.__class__.__name__,
                count=len(attachments),
            )
        finally:
            if pool is not None:
                await pool.aclose()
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
    from app.services.execution import execute_claimed_run

    await _tracked(
        ctx,
        run_id,
        request_id,
        lambda: execute_claimed_run(run_id, redis=ctx.get("redis")),
        traceparent,
    )


async def resume_investigation(
    ctx: dict, run_id: str, decision: dict | None = None, request_id: str = "", traceparent: str = ""
) -> None:
    """Load the follow-up or approval from Postgres. The Redis body is not the source of truth."""

    del decision
    from app.services.execution import execute_claimed_run

    await _tracked(
        ctx,
        run_id,
        request_id,
        lambda: execute_claimed_run(run_id, redis=ctx.get("redis")),
        traceparent,
    )


async def process_attachment(ctx: dict, attachment_id: str, request_id: str = "", traceparent: str = "") -> None:
    from app.services.uploads import execute_claimed_attachment

    token = _bind(request_id, traceparent)
    touch_worker()
    active: set[str] = ctx.setdefault("active_attachments", set())
    active.add(attachment_id)
    started = asyncio.get_running_loop().time()
    outcome = "completed"
    try:
        await execute_claimed_attachment(attachment_id, redis=ctx.get("redis"))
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
