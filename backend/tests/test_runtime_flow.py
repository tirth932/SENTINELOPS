"""Workflow and security checks against the Compose database. Skips when Postgres is down."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app.db import SessionLocal, engine
from app.main import app
from app.models import AgentRun, Attachment, UploadIntent
from app.services.uploads import _attachment_fence
from tests.test_tenants import _headers, _wipe

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _postgres_up() -> None:
    await engine.dispose()
    try:
        async with SessionLocal() as session:
            await session.execute(select(func.count()).select_from(AgentRun))
    except (OSError, OperationalError) as exc:
        pytest.skip(f"Postgres is not reachable ({exc.__class__.__name__})")


async def test_worker_runs_a_new_investigation_and_other_orgs_cannot_see_it():
    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            try:
                first = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"flow-a-{stamp}@example.com", "name": "Flow A", "password": "Flow-Boundary-2026"},
                )
                assert first.status_code == 201, first.text
                headers_a = _headers(first.json(), client.cookies)
                users.append(first.json()["user"]["id"])
                client.cookies.clear()
                second = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"flow-b-{stamp}@example.com", "name": "Flow B", "password": "Flow-Boundary-2026"},
                )
                assert second.status_code == 201, second.text
                headers_b = _headers(second.json(), client.cookies)
                users.append(second.json()["user"]["id"])

                created = await client.post(
                    "/api/v1/sandbox/incidents",
                    json={"scenario_key": "pool_exhaustion"},
                    headers=headers_a,
                )
                assert created.status_code == 201, created.text
                incident_id = created.json()["id"]
                hidden = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_b)
                assert hidden.status_code == 404
                foreign = await client.post(
                    f"/api/v1/incidents/{incident_id}/attachments",
                    files={"file": ("notes.log", b"2026-04-02T10:00:00Z ERROR checkout timeout\n", "text/plain")},
                    headers=headers_b,
                )
                assert foreign.status_code == 404

                started = await client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=headers_a)
                assert started.status_code == 202, started.text
                status = "queued"
                detail = None
                paused = {
                    "awaiting_input",
                    "awaiting_approval",
                    "completed",
                    "failed",
                    "needs_evidence",
                    "root_cause_identified",
                    "awaiting_configuration",
                    "cancelled",
                    "partially_completed",
                }
                for _ in range(45):
                    detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
                    assert detail.status_code == 200
                    status = (detail.json().get("run") or {}).get("status") or ""
                    if status in paused:
                        break
                    await asyncio.sleep(2)
                assert status in paused, detail.text if detail is not None else status
                refreshed = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
                assert refreshed.json()["run"]["status"] == status

                if status == "awaiting_input":
                    answer = await client.post(
                        f"/api/v1/incidents/{incident_id}/follow-ups",
                        json={"answer": "The pool chart shows the checkout database."},
                        headers=headers_a,
                    )
                    assert answer.status_code == 202, answer.text
                    again = await client.post(
                        f"/api/v1/incidents/{incident_id}/follow-ups",
                        json={"answer": "A second answer must be rejected."},
                        headers=headers_a,
                    )
                    assert again.status_code == 409
                if status == "awaiting_approval":
                    approval_id = refreshed.json()["approval"]["id"]
                    decision = await client.post(
                        f"/api/v1/incidents/{incident_id}/approvals/{approval_id}",
                        json={"decision": "reject", "comment": "Do not change production."},
                        headers=headers_a,
                    )
                    assert decision.status_code == 200, decision.text
                    repeat = await client.post(
                        f"/api/v1/incidents/{incident_id}/approvals/{approval_id}",
                        json={"decision": "approve", "comment": "Conflicting decision."},
                        headers=headers_b,
                    )
                    assert repeat.status_code in {404, 409}
            finally:
                for user_id in users:
                    await _wipe(user_id)


async def test_expired_intent_and_stale_attachment_claim_cannot_commit():
    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            try:
                owner = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"sec-a-{stamp}@example.com", "name": "Sec A", "password": "Sec-Boundary-2026"},
                )
                assert owner.status_code == 201, owner.text
                headers = _headers(owner.json(), client.cookies)
                users.append(owner.json()["user"]["id"])
                created = await client.post(
                    "/api/v1/incidents",
                    json={"title": "Upload fence", "description": "Local security check for one organization."},
                    headers=headers,
                )
                assert created.status_code == 201, created.text
                incident_id = uuid.UUID(created.json()["id"])
                client.cookies.clear()
                other = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"sec-b-{stamp}@example.com", "name": "Sec B", "password": "Sec-Boundary-2026"},
                )
                assert other.status_code == 201, other.text
                headers_b = _headers(other.json(), client.cookies)
                users.append(other.json()["user"]["id"])

                async with SessionLocal() as session:
                    run = await session.scalar(select(AgentRun).where(AgentRun.incident_id == incident_id))
                    org_id = run.org_id if run is not None else None
                    if org_id is None:
                        from app.models import Incident

                        org_id = (await session.get(Incident, incident_id)).org_id
                    intent = UploadIntent(
                        org_id=org_id,
                        incident_id=incident_id,
                        object_key=f"orgs/{org_id}/incidents/{incident_id}/{uuid.uuid4()}/notes.log",
                        filename="notes.log",
                        media_type="text/plain",
                        size_bytes=32,
                        expires_at=datetime.now(UTC) - timedelta(minutes=1),
                    )
                    session.add(intent)
                    attachment = Attachment(
                        org_id=org_id,
                        incident_id=incident_id,
                        object_key=f"orgs/{org_id}/incidents/{incident_id}/owned.log",
                        filename="owned.log",
                        media_type="text/plain",
                        size_bytes=16,
                        sha256=uuid.uuid4().hex,
                        status="processing",
                        claim_token=uuid.uuid4(),
                    )
                    session.add(attachment)
                    await session.commit()
                    intent_id = intent.id
                    attachment_id = attachment.id
                    token = attachment.claim_token

                stolen = await client.post(
                    f"/api/v1/incidents/{incident_id}/uploads/complete",
                    json={"intent_id": str(intent_id)},
                    headers=headers_b,
                )
                assert stolen.status_code == 404
                expired = await client.post(
                    f"/api/v1/incidents/{incident_id}/uploads/complete",
                    json={"intent_id": str(intent_id)},
                    headers=headers,
                )
                assert expired.status_code == 409
                async with SessionLocal() as session:
                    assert await _attachment_fence(session, attachment_id, uuid.uuid4()) is False
                    row = await session.get(Attachment, attachment_id)
                    assert row is not None and row.claim_token == token and row.status == "processing"
            finally:
                for user_id in users:
                    await _wipe(user_id)


async def _queued_run(client: AsyncClient, headers: dict[str, str]) -> tuple[uuid.UUID, uuid.UUID]:
    created = await client.post(
        "/api/v1/sandbox/incidents",
        json={"scenario_key": "pool_exhaustion"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    incident_id = uuid.UUID(created.json()["id"])
    async with SessionLocal() as session:
        from app.models import Incident

        incident = await session.get(Incident, incident_id)
        assert incident is not None
        run = AgentRun(
            org_id=incident.org_id,
            incident_id=incident.id,
            status="queued",
            thread_id=str(uuid.uuid4()),
            model_provider="deterministic",
            model_name="rules-v1",
        )
        session.add(run)
        await session.commit()
        return incident_id, run.id


async def test_live_checkpoint_fence_and_one_claim():
    """A newer claim owns the row. The previous token cannot overwrite the Postgres checkpoint."""

    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    run_id: uuid.UUID | None = None
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            try:
                owner = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"fence-{stamp}@example.com", "name": "Fence", "password": "Fence-Boundary-2026"},
                )
                assert owner.status_code == 201, owner.text
                headers = _headers(owner.json(), client.cookies)
                users.append(owner.json()["user"]["id"])
                _incident_id, run_id = await _queued_run(client, headers)

                from app.services.execution import claim_expired_run, claim_queued_run

                async def claim_once():
                    async with SessionLocal() as session:
                        return await claim_queued_run(session, run_id)

                first, second = await asyncio.gather(claim_once(), claim_once())
                tokens = [item for item in (first, second) if item is not None]
                assert len(tokens) == 1
                token = tokens[0]

                from langgraph.checkpoint.base import empty_checkpoint
                from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

                from app.config import get_settings
                from app.services.checkpoints import (
                    CheckpointOwnershipError,
                    FencedSaver,
                    claim_scope,
                )

                config = {"configurable": {"thread_id": str(run_id), "checkpoint_ns": ""}}
                async with AsyncPostgresSaver.from_conn_string(get_settings().checkpointer_url) as raw:
                    await raw.setup()
                    saver = FencedSaver(raw)
                    scope = claim_scope.set((run_id, token))
                    try:
                        current = empty_checkpoint()
                        await saver.aput(config, current, {"source": "loop", "step": 0, "parents": {}}, {})
                        async with SessionLocal() as session:
                            stored = await session.get(AgentRun, run_id)
                            assert stored is not None
                            stored.claim_token = uuid.uuid4()
                            stored.lease_until = datetime.now(UTC) + timedelta(seconds=45)
                            await session.commit()
                        with pytest.raises(CheckpointOwnershipError):
                            await saver.aput(
                                config,
                                empty_checkpoint(),
                                {"source": "loop", "step": 1, "parents": {}},
                                {},
                            )
                        loaded = await saver.aget_tuple(config)
                        assert loaded is not None
                        assert loaded.checkpoint["id"] == current["id"]
                    finally:
                        claim_scope.reset(scope)

                async with SessionLocal() as session:
                    stored = await session.get(AgentRun, run_id)
                    assert stored is not None
                    stored.status = "failed"
                    stored.claim_token = None
                    stored.lease_until = None
                    await session.commit()
                async with SessionLocal() as session:
                    assert await claim_queued_run(session, run_id) is None
                async with SessionLocal() as session:
                    stored = await session.get(AgentRun, run_id)
                    assert stored is not None
                    stored.status = "running"
                    stored.lease_until = datetime.now(UTC) - timedelta(seconds=5)
                    await session.commit()
                async with SessionLocal() as session:
                    recovered = await claim_expired_run(session, run_id)
                assert recovered is not None and recovered != token
            finally:
                if run_id is not None:
                    async with SessionLocal() as session:
                        await session.execute(
                            text("DELETE FROM checkpoint_writes WHERE thread_id = :thread"),
                            {"thread": str(run_id)},
                        )
                        await session.execute(
                            text("DELETE FROM checkpoint_blobs WHERE thread_id = :thread"),
                            {"thread": str(run_id)},
                        )
                        await session.execute(
                            text("DELETE FROM checkpoints WHERE thread_id = :thread"),
                            {"thread": str(run_id)},
                        )
                        await session.commit()
                for user_id in users:
                    await _wipe(user_id)


async def test_missed_wakeup_runs_once_through_continuation():
    """A queued run with no Redis job is executed by continuation, and a second caller does not finish it too."""

    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=180) as client:
            try:
                owner = await client.post(
                    "/api/v1/auth/register",
                    json={"email": f"wake-{stamp}@example.com", "name": "Wake", "password": "Wake-Boundary-2026"},
                )
                assert owner.status_code == 201, owner.text
                headers = _headers(owner.json(), client.cookies)
                users.append(owner.json()["user"]["id"])
                incident_id, _run_id = await _queued_run(client, headers)

                async def once():
                    return await client.post(f"/api/v1/incidents/{incident_id}/continuation", headers=headers)

                first, second = await asyncio.gather(once(), once())
                responses = [first, second]
                assert all(item.status_code in {200, 409} for item in responses)
                finished = [item for item in responses if item.status_code == 200 and item.json().get("status") == "finished"]
                assert len(finished) == 1
                detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers)
                assert detail.status_code == 200
                assert detail.json()["run"]["status"] != "queued"
            finally:
                for user_id in users:
                    await _wipe(user_id)
