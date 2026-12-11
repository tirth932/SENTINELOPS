"""Claim a run, hold its advisory lock for the graph call, and commit only with that claim."""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging import log

LEASE_SECONDS = 45
HEARTBEAT_SECONDS = 15


def lease_deadline(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)) + timedelta(seconds=LEASE_SECONDS)


async def claim_queued_run(session: AsyncSession, run_id: uuid.UUID, token: uuid.UUID | None = None) -> uuid.UUID | None:
    """Atomically move one queued run to running. Zero rows means this caller lost."""

    claim = token or uuid.uuid4()
    now = datetime.now(UTC)
    result = await session.execute(
        text(
            """
            UPDATE agent_runs
            SET status = 'running',
                claim_token = :token,
                lease_until = :lease_until,
                started_at = COALESCE(started_at, :started_at)
            WHERE id = :id
              AND status = 'queued'
              AND claim_token IS NULL
            RETURNING claim_token
            """
        ),
        {"id": run_id, "token": claim, "lease_until": lease_deadline(now), "started_at": now},
    )
    if result.first() is None:
        return None
    await session.commit()
    return claim


async def claim_expired_run(session: AsyncSession, run_id: uuid.UUID, token: uuid.UUID | None = None) -> uuid.UUID | None:
    """Replace the token on a running row whose lease is missing or already over. Status stays running."""

    claim = token or uuid.uuid4()
    now = datetime.now(UTC)
    result = await session.execute(
        text(
            """
            UPDATE agent_runs
            SET claim_token = :token,
                lease_until = :lease_until
            WHERE id = :id
              AND status = 'running'
              AND (lease_until IS NULL OR lease_until < :now)
            RETURNING claim_token
            """
        ),
        {"id": run_id, "token": claim, "lease_until": lease_deadline(now), "now": now},
    )
    if result.first() is None:
        return None
    await session.commit()
    return claim


async def heartbeat(session: AsyncSession, run_id: uuid.UUID, token: uuid.UUID) -> bool:
    """Extend the lease. False means this token no longer owns the run."""

    result = await session.execute(
        text(
            """
            UPDATE agent_runs
            SET lease_until = :lease_until
            WHERE id = :id
              AND claim_token = :token
            RETURNING id
            """
        ),
        {"id": run_id, "token": token, "lease_until": lease_deadline()},
    )
    if result.first() is None:
        await session.rollback()
        return False
    await session.commit()
    return True


async def require_claim(session: AsyncSession, run_id: uuid.UUID, token: uuid.UUID) -> bool:
    """Fence the open transaction. A stale token matches zero rows and must roll back."""

    result = await session.execute(
        text(
            """
            UPDATE agent_runs
            SET claim_token = :token
            WHERE id = :id
              AND claim_token = :token
            RETURNING id
            """
        ),
        {"id": run_id, "token": token},
    )
    return result.first() is not None


async def claim_status(
    session: AsyncSession,
    run_id: uuid.UUID,
    expected: str,
    token: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Move one waiting run to running. The caller has already checked that durable input exists."""

    claim = token or uuid.uuid4()
    now = datetime.now(UTC)
    result = await session.execute(
        text(
            """
            UPDATE agent_runs
            SET status = 'running',
                claim_token = :token,
                lease_until = :lease_until,
                started_at = COALESCE(started_at, :started_at)
            WHERE id = :id
              AND status = :expected
              AND claim_token IS NULL
            RETURNING claim_token
            """
        ),
        {
            "id": run_id,
            "token": claim,
            "lease_until": lease_deadline(now),
            "started_at": now,
            "expected": expected,
        },
    )
    if result.first() is None:
        return None
    await session.commit()
    return claim


async def execute_claimed_run(
    run_id: str,
    redis=None,
    *,
    lock=None,
    session_factory=None,
    close_saver: Callable[[], Awaitable[None]] | None = None,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> str:
    """Try the run lock, then claim, then run the graph. A missed lock does not claim.

    close_saver runs after the graph task has been awaited and before the advisory lock is released.
    The worker passes none because it keeps the process checkpointer. A continuation passes its own closer.
    """

    from app.services.locks import DirectRunLock, run_lock_keys
    from app.services.runs import execute_run

    parsed = uuid.UUID(run_id)
    if session_factory is None:
        from app.db import SessionLocal

        session_factory = SessionLocal
    owns_lock = lock is None
    if lock is None:
        from app.config import get_settings

        lock = DirectRunLock(get_settings().database_url)
    key = run_lock_keys(parsed)
    work_task: asyncio.Task | None = None
    beat_task: asyncio.Task | None = None
    started = False
    try:
        if owns_lock:
            await lock.connect()
        if not await lock.try_lock(key):
            return "contended"
        async with session_factory() as session:
            token = await claim_queued_run(session, parsed)
            if token is None:
                token = await claim_expired_run(session, parsed)
            if token is None:
                from app.services.resume import claim_if_waiting

                token = await claim_if_waiting(session, parsed)
        if token is None:
            return "not_claimed"
        started = True
        lost = asyncio.Event()

        async def beat() -> None:
            try:
                while not lost.is_set():
                    await asyncio.sleep(heartbeat_seconds)
                    if lost.is_set():
                        return
                    async with session_factory() as session:
                        if not await heartbeat(session, parsed, token):
                            lost.set()
                            return
            except asyncio.CancelledError:
                raise

        beat_task = asyncio.create_task(beat())
        work_task = asyncio.create_task(execute_run(run_id, redis, claim_token=token))
        lost_wait = asyncio.create_task(lost.wait())
        try:
            await asyncio.wait({work_task, lost_wait}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            lost_wait.cancel()
        if lost.is_set() and not work_task.done():
            work_task.cancel()
            try:
                await work_task
            except asyncio.CancelledError:
                pass
            return "lost"
        await work_task
        return "finished"
    finally:
        original = sys.exc_info()[1]
        deferred: BaseException | None = None
        if work_task is not None and not work_task.done():
            work_task.cancel()
            try:
                await work_task
            except asyncio.CancelledError:
                pass
        if beat_task is not None:
            beat_task.cancel()
            try:
                await beat_task
            except asyncio.CancelledError:
                pass
        try:
            if close_saver is not None and started:
                await close_saver()
        except (Exception, asyncio.CancelledError) as exc:
            deferred = exc
        try:
            if owns_lock:
                await lock.aclose()
            else:
                await lock.unlock(key)
        except (Exception, asyncio.CancelledError) as exc:
            if deferred is None or isinstance(exc, asyncio.CancelledError):
                deferred = exc
            else:
                log.warning("run_lock_release_failed", error_category="lock", error_type=type(exc).__name__)
        if isinstance(deferred, asyncio.CancelledError):
            raise deferred
        if deferred is not None and original is None:
            raise deferred
        if deferred is not None:
            log.warning("run_cleanup_suppressed", error_category="lock", error_type=type(deferred).__name__)
