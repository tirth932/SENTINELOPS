"""Durable resume selection, continuation eligibility, and upload key safety. No hosted database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.services.continuation import needs_continuation
from app.services.locks import direct_lock_dsn
from app.services.resume import ResumeMismatch, choose_invocation
from app.services.uploads import direct_object_key
from app.worker import WorkerSettings, resume_investigation


def _run(status: str, lease: datetime | None = None):
    return SimpleNamespace(id=uuid.uuid4(), status=status, lease_until=lease)


def _event(run_id, seq: int, kind: str):
    return SimpleNamespace(run_id=run_id, seq=seq, kind=kind)


def test_pending_follow_up_stays_open_when_a_later_event_is_not_the_answer():
    from app.api.v1.routes import _pending_follow_up

    incident = SimpleNamespace(status="awaiting_input")
    prompt = SimpleNamespace(kind="follow_up", seq=2, payload={"questions": ["Which line?"]})
    later = SimpleNamespace(kind="stage", seq=3, payload={})
    pending = _pending_follow_up(incident, [prompt, later])
    assert pending is not None and pending["status"] == "pending"
    answer = SimpleNamespace(kind="follow_up_answer", seq=4, payload={"text": "the timeout"})
    assert _pending_follow_up(incident, [prompt, later, answer]) is None
    incident.status = "needs_evidence"
    assert _pending_follow_up(incident, [prompt]) is None


def test_needs_continuation_for_queued_expired_and_answered_work():
    now = datetime.now(UTC)
    queued = _run("queued")
    assert needs_continuation(queued, [], None, [], now) is True
    live = _run("running", now + timedelta(seconds=30))
    assert needs_continuation(live, [], None, [], now) is False
    expired = _run("running", now - timedelta(seconds=1))
    assert needs_continuation(expired, [], None, [], now) is True
    waiting = _run("awaiting_input")
    events = [_event(waiting.id, 1, "follow_up")]
    assert needs_continuation(waiting, events, None, [], now) is False
    events.append(_event(waiting.id, 2, "follow_up_answer"))
    assert needs_continuation(waiting, events, None, [], now) is True
    approval = _run("awaiting_approval")
    pending = SimpleNamespace(status="pending")
    decided = SimpleNamespace(status="approve")
    assert needs_continuation(approval, [], pending, [], now) is False
    assert needs_continuation(approval, [], decided, [], now) is True
    uploaded = SimpleNamespace(status="uploaded", lease_until=None)
    assert needs_continuation(None, [], None, [uploaded], now) is True
    done = _run("completed")
    assert needs_continuation(done, [], None, [], now) is False


class _Snapshot:
    def __init__(self, paused: bool, payload: dict | None, values: dict | None):
        self.interrupts = [SimpleNamespace(value=payload)] if paused else []
        self.values = values


def test_follow_up_resume_uses_the_stored_answer():
    snapshot = _Snapshot(True, {"kind": "follow_up"}, {"status": "paused"})
    command = choose_invocation(snapshot, "the timeout is in the gateway", None, {"fresh": True})
    assert command.resume == {"kind": "follow_up", "answer": "the timeout is in the gateway"}


def test_approval_resume_uses_the_stored_decision():
    snapshot = _Snapshot(True, {"action": "update_demo_configuration"}, {"status": "paused"})
    command = choose_invocation(snapshot, None, {"decision": "approve", "comment": "go"}, {"fresh": True})
    assert command.resume == {"decision": "approve", "comment": "go"}


def test_missing_answer_fails_closed():
    snapshot = _Snapshot(True, {"kind": "follow_up"}, {"status": "paused"})
    with pytest.raises(ResumeMismatch):
        choose_invocation(snapshot, None, None, {"fresh": True})


def test_recovery_without_an_interrupt_continues_the_checkpoint():
    snapshot = _Snapshot(False, None, {"status": "investigating"})
    assert choose_invocation(snapshot, None, None, {"fresh": True}) is None


def test_empty_checkpoint_starts_fresh():
    snapshot = _Snapshot(False, None, {})
    assert choose_invocation(snapshot, None, None, {"fresh": True}) == {"fresh": True}


def test_object_keys_stay_inside_the_organization():
    org_id, incident_id, intent_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    key = direct_object_key(org_id, incident_id, intent_id, "../other/../../secret.log")
    assert key.startswith(f"orgs/{org_id}/")
    assert ".." not in key.split("/")
    assert key.endswith("secret.log")


def test_run_lock_still_rejects_a_pooler_host():
    with pytest.raises(ValueError, match="direct Postgres host"):
        direct_lock_dsn("postgresql://user:secret@ep-example-pooler.region.aws.neon.tech/app")


@pytest.mark.asyncio
async def test_resume_job_uses_the_shared_executor(monkeypatch):
    seen: list[str] = []

    async def fake(run_id, redis=None):
        del redis
        seen.append(run_id)

    monkeypatch.setattr("app.services.execution.execute_claimed_run", fake)
    await resume_investigation({"active_runs": set()}, "run-9", {"kind": "follow_up", "answer": "ignored"})
    assert seen == ["run-9"]
    assert [fn.__name__ for fn in WorkerSettings.functions] == [
        "run_investigation",
        "resume_investigation",
        "process_attachment",
    ]
