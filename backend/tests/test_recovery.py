"""Interrupted-run decisions. These do not boot a worker."""

from __future__ import annotations

import pytest

from app.services.recovery import decide_recovery


def test_a_live_run_is_left_alone():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=False,
        stale=False,
        resume_count=0,
    ) == "leave"


def test_a_stored_report_is_not_rebuilt():
    assert decide_recovery(
        has_report=True,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "keep_report"


def test_a_pending_checkpoint_resumes_once():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=False,
        resume_count=0,
    ) == "resume"
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=1,
    ) == "cancel"


def test_a_run_without_a_checkpoint_is_cancelled():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=False,
        checkpoint_finished=False,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "cancel"


def test_a_finished_run_is_left_alone():
    assert decide_recovery(
        has_report=True,
        checkpoint_pending=False,
        checkpoint_finished=True,
        interrupted=False,
        stale=False,
        resume_count=0,
    ) == "leave"


def test_a_stale_run_follows_the_same_decision():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=False,
        checkpoint_finished=False,
        interrupted=False,
        stale=True,
        resume_count=0,
    ) == "cancel"
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=False,
        stale=True,
        resume_count=0,
    ) == "resume"


def test_an_unreadable_checkpoint_cancels():
    from app.services.recovery import checkpoint_flags

    pending, finished = checkpoint_flags(None, readable=False)
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=pending,
        checkpoint_finished=finished,
        interrupted=True,
        stale=True,
        resume_count=0,
    ) == "cancel"


def test_a_second_resume_cancels():
    assert decide_recovery(
        has_report=False,
        checkpoint_pending=True,
        checkpoint_finished=False,
        interrupted=True,
        stale=False,
        resume_count=1,
    ) == "cancel"


def test_two_skip_locked_callers_cannot_both_claim_the_row():
    import inspect

    from app.services.runs import reconcile_attachments

    source = inspect.getsource(reconcile_attachments)
    assert source.count("skip_locked=True") >= 2
    assert "attachment.created_at" not in source


def test_a_young_processing_attachment_is_requeued_when_its_worker_is_gone():
    from app.services.recovery import attachment_needs_requeue

    assert attachment_needs_requeue(status="processing", worker_holds_lock=False) is True
    assert attachment_needs_requeue(status="processing", worker_holds_lock=True) is False
    assert attachment_needs_requeue(status="uploaded", worker_holds_lock=False) is True
    assert attachment_needs_requeue(status="ready", worker_holds_lock=False) is False
    assert attachment_needs_requeue(status="failed", worker_holds_lock=False) is False


@pytest.mark.asyncio
async def test_shutdown_requeue_keeps_the_failure_when_redis_is_down():
    from app.services.runs import requeue_attachments

    class Pool:
        def __init__(self) -> None:
            self.jobs: list[str] = []

        async def enqueue_job(self, name: str, attachment_id: str, request_id: str, _job_id: str) -> None:
            if attachment_id == "lost":
                raise ConnectionError("redis down")
            self.jobs.append(_job_id)

    pool = Pool()
    failed = await requeue_attachments(pool, ["lost", "kept"])
    assert failed == ["lost"]
    assert pool.jobs == ["attachment:kept"]
    again = await requeue_attachments(pool, ["kept"])
    assert again == []
    assert pool.jobs == ["attachment:kept", "attachment:kept"]
    assert pool.jobs[0] == pool.jobs[1]


@pytest.mark.asyncio
async def test_periodic_reconciliation_retries_after_redis_returns():
    import asyncio

    from app.worker import reconcile_until_stopped

    calls: list[str] = []
    stop = asyncio.Event()

    async def reconcile() -> None:
        calls.append("try")
        if len(calls) == 1:
            raise ConnectionError("redis down")
        stop.set()

    passes = await reconcile_until_stopped(stop, reconcile, 0.01)
    assert calls == ["try", "try"]
    assert passes == 2


@pytest.mark.asyncio
async def test_reconciliation_stops_without_a_pass_when_shutdown_is_already_requested():
    import asyncio

    from app.worker import reconcile_until_stopped

    stop = asyncio.Event()
    stop.set()
    calls: list[str] = []

    async def reconcile() -> None:
        calls.append("try")

    passes = await reconcile_until_stopped(stop, reconcile, 30)
    assert passes == 0
    assert calls == []


@pytest.mark.asyncio
async def test_worker_shutdown_releases_the_attachment_before_a_redis_outage(monkeypatch):
    from app.worker import shutdown

    released: list[str] = []

    async def release(attachment_id: str) -> None:
        released.append(attachment_id)

    class Pool:
        async def enqueue_job(self, *args, **kwargs) -> None:
            raise ConnectionError("redis down")

        async def aclose(self) -> None:
            return None

    async def create_pool(settings: object) -> Pool:
        return Pool()

    async def close_checkpointer() -> None:
        return None

    monkeypatch.setattr("app.worker.release_attachment", release)
    monkeypatch.setattr("app.worker.close_checkpointer", close_checkpointer)
    monkeypatch.setattr("arq.create_pool", create_pool)
    await shutdown({"active_runs": [], "active_attachments": ["attachment-1"], "redis": None})
    assert released == ["attachment-1"]
