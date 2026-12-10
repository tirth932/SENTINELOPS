"""Live follow-up and approval resume against Compose Postgres, the API, and the worker."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import AgentRun, ApprovalRequest, IncidentEvent
from tests.test_runtime_flow import _postgres_up
from tests.test_tenants import _headers, _wipe

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _register(client: AsyncClient, stamp: str, label: str) -> tuple[dict[str, str], str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": f"{label}-{stamp}@example.com", "name": label, "password": "Resume-Boundary-2026"},
    )
    assert response.status_code == 201, response.text
    return _headers(response.json(), client.cookies), response.json()["user"]["id"]


async def _until(client: AsyncClient, incident_id: str, headers: dict[str, str], wanted: set[str], seconds: int = 90):
    last = ""
    body: dict = {}
    for _ in range(seconds):
        detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers)
        assert detail.status_code == 200, detail.text
        body = detail.json()
        last = (body.get("run") or {}).get("status") or ""
        if last in wanted:
            return body
        await asyncio.sleep(1)
    raise AssertionError(last or body)


async def test_follow_up_answer_resumes_the_same_run():
    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=180) as client:
            try:
                headers, user_id = await _register(client, stamp, "follow")
                users.append(user_id)
                client.cookies.clear()
                other_headers, other_id = await _register(client, stamp, "follow-other")
                users.append(other_id)
                created = await client.post(
                    "/api/v1/incidents",
                    json={
                        "title": "Checkout has no evidence yet",
                        "description": "Checkout failed and no file has been attached.",
                    },
                    headers=headers,
                )
                assert created.status_code == 201, created.text
                incident_id = created.json()["id"]
                blocked = await client.post(
                    f"/api/v1/incidents/{incident_id}/investigations",
                    headers=other_headers,
                )
                assert blocked.status_code == 404
                missing_csrf = await client.post(
                    f"/api/v1/incidents/{incident_id}/investigations",
                    headers={"cookie": headers["cookie"]},
                )
                assert missing_csrf.status_code == 403
                started = await client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=headers)
                assert started.status_code == 202, started.text
                paused = await _until(client, incident_id, headers, {"awaiting_input"})
                run_id = paused["run"]["id"]
                foreign = await client.post(
                    f"/api/v1/incidents/{incident_id}/follow-ups",
                    json={"answer": "Another organization must not answer."},
                    headers=other_headers,
                )
                assert foreign.status_code == 404
                answer = "The checkout database is the one that timed out."
                accepted = await client.post(
                    f"/api/v1/incidents/{incident_id}/follow-ups",
                    json={"answer": answer},
                    headers=headers,
                )
                assert accepted.status_code == 202, accepted.text
                duplicate = await client.post(
                    f"/api/v1/incidents/{incident_id}/follow-ups",
                    json={"answer": "A second answer must be rejected."},
                    headers=headers,
                )
                assert duplicate.status_code == 409

                async def once():
                    return await client.post(f"/api/v1/incidents/{incident_id}/continuation", headers=headers)

                first, second = await asyncio.gather(once(), once())
                assert {first.status_code, second.status_code} <= {200, 409}
                finished = [
                    item for item in (first, second) if item.status_code == 200 and item.json().get("status") == "finished"
                ]
                assert len(finished) <= 1
                resumed = await _until(
                    client,
                    incident_id,
                    headers,
                    {"completed", "failed", "needs_evidence", "root_cause_identified", "escalated", "partially_completed"},
                )
                assert resumed["run"]["id"] == run_id
                async with SessionLocal() as session:
                    answers = list(
                        await session.scalars(
                            select(IncidentEvent).where(
                                IncidentEvent.run_id == uuid.UUID(run_id),
                                IncidentEvent.kind == "follow_up_answer",
                            )
                        )
                    )
                assert len(answers) == 1
                assert answers[0].payload["text"] == answer
            finally:
                for user_id in users:
                    await _wipe(user_id)


async def test_approval_decision_resumes_the_same_run():
    await _postgres_up()
    stamp = uuid.uuid4().hex[:8]
    users: list[str] = []
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", timeout=180) as client:
            try:
                headers, user_id = await _register(client, stamp, "approve")
                users.append(user_id)
                client.cookies.clear()
                other_headers, other_id = await _register(client, stamp, "approve-other")
                users.append(other_id)
                created = await client.post(
                    "/api/v1/sandbox/incidents",
                    json={"scenario_key": "pool_exhaustion"},
                    headers=headers,
                )
                assert created.status_code == 201, created.text
                incident_id = created.json()["id"]
                started = await client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=headers)
                assert started.status_code == 202, started.text
                paused = await _until(client, incident_id, headers, {"awaiting_approval"})
                run_id = paused["run"]["id"]
                approval = paused["approval"]
                assert approval["status"] == "pending"
                foreign = await client.post(
                    f"/api/v1/incidents/{incident_id}/approvals/{approval['id']}",
                    json={"decision": "approve", "comment": "Another organization."},
                    headers=other_headers,
                )
                assert foreign.status_code == 404
                decision = await client.post(
                    f"/api/v1/incidents/{incident_id}/approvals/{approval['id']}",
                    json={"decision": "reject", "comment": "Do not change the pool."},
                    headers=headers,
                )
                assert decision.status_code == 200, decision.text
                conflict = await client.post(
                    f"/api/v1/incidents/{incident_id}/approvals/{approval['id']}",
                    json={"decision": "approve", "comment": "A conflicting decision."},
                    headers=headers,
                )
                assert conflict.status_code == 404
                async with SessionLocal() as session:
                    stored = await session.get(ApprovalRequest, uuid.UUID(approval["id"]))
                    assert stored is not None and stored.status == "reject"
                    runs = await session.scalar(select(func.count()).select_from(AgentRun).where(AgentRun.incident_id == uuid.UUID(incident_id)))
                assert runs == 1

                async def once():
                    return await client.post(f"/api/v1/incidents/{incident_id}/continuation", headers=headers)

                first, second = await asyncio.gather(once(), once())
                assert {first.status_code, second.status_code} <= {200, 409}
                finished = [
                    item for item in (first, second) if item.status_code == 200 and item.json().get("status") == "finished"
                ]
                assert len(finished) <= 1
                resumed = await _until(
                    client,
                    incident_id,
                    headers,
                    {"completed", "escalated", "failed", "resolved", "needs_evidence", "root_cause_identified"},
                )
                assert resumed["run"]["id"] == run_id
                assert resumed["approval"]["status"] == "reject"
            finally:
                for user_id in users:
                    await _wipe(user_id)
