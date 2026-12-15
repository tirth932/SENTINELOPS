"""Two registered organizations cannot read each other's incident, file, follow-up, or report."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db import SessionLocal, engine
from app.main import app
from app.models import (
    AgentRun,
    AgentTask,
    AgentToolCall,
    ApprovalEvent,
    ApprovalRequest,
    Attachment,
    AuditLog,
    ConnectorConfig,
    Document,
    DocumentChunk,
    EvaluationResult,
    EvaluationRun,
    EvidenceRecord,
    ExtractionJob,
    Incident,
    IncidentEvent,
    Membership,
    MemoryItem,
    MemoryRelationship,
    Organization,
    RemediationAction,
    RemediationPlan,
    RootCauseHypothesis,
    Runbook,
    Service,
    ServiceDependency,
    Session,
    SimMutation,
    UploadIntent,
    User,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _headers(payload: dict, cookies) -> dict[str, str]:
    session = cookies.get("so_session", "")
    csrf = cookies.get("so_csrf", "") or payload["csrf_token"]
    return {"cookie": f"so_session={session}; so_csrf={csrf}", "x-csrf-token": payload["csrf_token"]}


async def _wipe(user_id: str) -> None:
    async with SessionLocal() as session:
        user = await session.get(User, uuid.UUID(user_id))
        if user is None:
            return
        membership = await session.scalar(select(Membership).where(Membership.user_id == user.id))
        org_id = membership.org_id if membership else None
        if org_id is not None:
            incident_ids = list(await session.scalars(select(Incident.id).where(Incident.org_id == org_id)))
            run_ids = list(await session.scalars(select(AgentRun.id).where(AgentRun.org_id == org_id)))
            if run_ids:
                request_ids = list(
                    await session.scalars(select(ApprovalRequest.id).where(ApprovalRequest.run_id.in_(run_ids)))
                )
                if request_ids:
                    await session.execute(delete(ApprovalEvent).where(ApprovalEvent.request_id.in_(request_ids)))
                plan_ids = list(
                    await session.scalars(select(RemediationPlan.id).where(RemediationPlan.run_id.in_(run_ids)))
                )
                if plan_ids:
                    await session.execute(delete(RemediationAction).where(RemediationAction.plan_id.in_(plan_ids)))
                await session.execute(delete(AgentTask).where(AgentTask.run_id.in_(run_ids)))
                await session.execute(delete(AgentToolCall).where(AgentToolCall.run_id.in_(run_ids)))
                await session.execute(delete(ApprovalRequest).where(ApprovalRequest.run_id.in_(run_ids)))
                await session.execute(delete(RemediationPlan).where(RemediationPlan.run_id.in_(run_ids)))
                await session.execute(delete(RootCauseHypothesis).where(RootCauseHypothesis.run_id.in_(run_ids)))
            await session.execute(delete(MemoryRelationship).where(MemoryRelationship.org_id == org_id))
            await session.execute(delete(MemoryItem).where(MemoryItem.org_id == org_id))
            if incident_ids:
                await session.execute(delete(SimMutation).where(SimMutation.incident_id.in_(incident_ids)))
                await session.execute(delete(EvidenceRecord).where(EvidenceRecord.incident_id.in_(incident_ids)))
                attachment_ids = list(
                    await session.scalars(select(Attachment.id).where(Attachment.incident_id.in_(incident_ids)))
                )
                if attachment_ids:
                    await session.execute(delete(ExtractionJob).where(ExtractionJob.attachment_id.in_(attachment_ids)))
                await session.execute(delete(UploadIntent).where(UploadIntent.incident_id.in_(incident_ids)))
                await session.execute(delete(Attachment).where(Attachment.incident_id.in_(incident_ids)))
                await session.execute(delete(IncidentEvent).where(IncidentEvent.incident_id.in_(incident_ids)))
            await session.execute(delete(AgentRun).where(AgentRun.org_id == org_id))
            if incident_ids:
                await session.execute(
                    select(Incident.id).where(Incident.id.in_(incident_ids)).with_for_update()
                )
                await session.execute(delete(IncidentEvent).where(IncidentEvent.incident_id.in_(incident_ids)))
            await session.execute(delete(Incident).where(Incident.org_id == org_id))
            document_ids = list(await session.scalars(select(Document.id).where(Document.org_id == org_id)))
            if document_ids:
                await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id.in_(document_ids)))
            await session.execute(delete(Document).where(Document.org_id == org_id))
            evaluation_ids = list(await session.scalars(select(EvaluationRun.id).where(EvaluationRun.org_id == org_id)))
            if evaluation_ids:
                await session.execute(delete(EvaluationResult).where(EvaluationResult.run_id.in_(evaluation_ids)))
            await session.execute(delete(EvaluationRun).where(EvaluationRun.org_id == org_id))
            await session.execute(delete(ConnectorConfig).where(ConnectorConfig.org_id == org_id))
            await session.execute(delete(AuditLog).where(AuditLog.org_id == org_id))
            await session.execute(delete(ServiceDependency).where(ServiceDependency.org_id == org_id))
            await session.execute(delete(Runbook).where(Runbook.org_id == org_id))
            await session.execute(delete(Service).where(Service.org_id == org_id))
            await session.execute(delete(Membership).where(Membership.org_id == org_id))
            await session.execute(delete(Organization).where(Organization.id == org_id))
        await session.execute(delete(Session).where(Session.user_id == user.id))
        await session.execute(delete(User).where(User.id == user.id))
        await session.commit()


async def test_two_organizations_cannot_read_each_other():
    await engine.dispose()
    stamp = uuid.uuid4().hex[:8]
    body = {"title": "Tenant boundary", "description": "This incident belongs to one organization."}
    users: list[str] = []
    async with app.router.lifespan_context(app):
        await _two_organizations(stamp, body, users)


async def _two_organizations(stamp: str, body: dict, users: list[str]) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        try:
            first = await client.post(
                "/api/v1/auth/register",
                json={"email": f"tenant-a-{stamp}@example.com", "name": "Tenant A", "password": "Tenant-Boundary-2026"},
            )
            assert first.status_code == 201, first.text
            headers_a = _headers(first.json(), client.cookies)
            users.append(first.json()["user"]["id"])
            client.cookies.clear()
            second = await client.post(
                "/api/v1/auth/register",
                json={"email": f"tenant-b-{stamp}@example.com", "name": "Tenant B", "password": "Tenant-Boundary-2026"},
            )
            assert second.status_code == 201, second.text
            headers_b = _headers(second.json(), client.cookies)
            users.append(second.json()["user"]["id"])
            client.cookies.clear()

            created = await client.post("/api/v1/incidents", json=body, headers=headers_a)
            assert created.status_code == 201, created.text
            incident_id = created.json()["id"]
            own = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
            assert own.status_code == 200
            assert own.json()["incident"]["title"] == "Tenant boundary"

            upload = await client.post(
                f"/api/v1/incidents/{incident_id}/attachments",
                files={"file": ("app.log", b"2026-04-02T10:00:00Z ERROR redis connection refused 6379\n", "text/plain")},
                headers=headers_a,
            )
            assert upload.status_code == 201, upload.text
            attachment_id = upload.json()["id"]
            extracted = None
            for _ in range(40):
                detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
                assert detail.status_code == 200
                extracted = next(
                    (item for item in detail.json().get("attachments") or [] if item["id"] == attachment_id),
                    None,
                )
                if extracted and extracted["status"] in {"ready", "failed"}:
                    break
                await asyncio.sleep(0.25)
            assert extracted and extracted["status"] == "ready", extracted

            other_incident = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_b)
            other_file = await client.get(
                f"/api/v1/incidents/{incident_id}/attachments/{attachment_id}", headers=headers_b
            )
            other_follow = await client.post(
                f"/api/v1/incidents/{incident_id}/follow-ups",
                json={"answer": "This is the other organization."},
                headers=headers_b,
            )
            other_report = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_b)
            other_delete = await client.delete(
                f"/api/v1/incidents/{incident_id}/attachments/{attachment_id}",
                headers=headers_b,
            )
            other_evidence = await client.get("/api/v1/evidence", headers=headers_b)
            own_file = await client.get(
                f"/api/v1/incidents/{incident_id}/attachments/{attachment_id}", headers=headers_a
            )
            assert own_file.status_code == 200
            assert "redis connection refused" in own_file.text
            other_run = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_b)
            for response in (other_incident, other_file, other_follow, other_report, other_delete, other_run):
                assert response.status_code == 404, response.text
                assert response.json()["error"]["code"] == "not_found"
                assert "Tenant boundary" not in response.text
                assert "redis connection refused" not in response.text
            assert other_evidence.status_code == 200
            assert "redis connection refused" not in other_evidence.text
            assert incident_id not in other_evidence.text

            created_b = await client.post("/api/v1/incidents", json=body, headers=headers_b)
            assert created_b.status_code == 201, created_b.text
            hidden = await client.get(f"/api/v1/incidents/{created_b.json()['id']}", headers=headers_a)
            assert hidden.status_code == 404

            started = await client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=headers_a)
            assert started.status_code == 202, started.text
            run_id = started.json()["run_id"]
            other_by_run = await client.get(f"/api/v1/incidents/{run_id}", headers=headers_b)
            assert other_by_run.status_code == 404
            assert run_id not in other_by_run.text
            assert "Tenant boundary" not in other_by_run.text
            assert "redis connection refused" not in other_by_run.text
            question = "Which log line is still missing for this tenant?"
            finished = None
            status = None
            answered = False
            for _ in range(90):
                detail = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
                assert detail.status_code == 200
                status = (detail.json().get("run") or {}).get("status")
                if status == "awaiting_input" and not answered:
                    reply = await client.post(
                        f"/api/v1/incidents/{incident_id}/follow-ups",
                        json={"answer": "The redis log line is the failure."},
                        headers=headers_a,
                    )
                    assert reply.status_code == 202, reply.text
                    answered = True
                if status in {
                    "completed",
                    "failed",
                    "cancelled",
                    "partially_completed",
                    "root_cause_identified",
                    "needs_evidence",
                    "escalated",
                    "resolved",
                }:
                    finished = detail.json()
                    break
                await asyncio.sleep(1)
            assert finished is not None, f"investigation did not finish; last status {status}"
            asked = await client.post(
                f"/api/v1/incidents/{incident_id}/questions",
                json={"question": question},
                headers=headers_a,
            )
            assert asked.status_code == 201, asked.text
            async with SessionLocal() as session:
                answers = (
                    await session.scalars(
                        select(IncidentEvent)
                        .where(IncidentEvent.incident_id == uuid.UUID(incident_id), IncidentEvent.kind == "answer")
                        .order_by(IncidentEvent.seq.desc())
                    )
                ).all()
                assert answers
                assert "usage" in (answers[0].payload or {})
                assert "grounding" in (answers[0].payload or {})
            history = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_a)
            assert history.status_code == 200
            assert question in history.text
            hidden_history = await client.get(f"/api/v1/incidents/{incident_id}", headers=headers_b)
            assert hidden_history.status_code == 404
            assert question not in hidden_history.text
            assert "Tenant boundary" not in hidden_history.text
            assert "redis connection refused" not in hidden_history.text

            async with SessionLocal() as session:
                orgs = []
                for user_id in users:
                    membership = await session.scalar(select(Membership).where(Membership.user_id == uuid.UUID(user_id)))
                    assert membership is not None
                    orgs.append(str(membership.org_id))
            assert orgs[0] != orgs[1]
            redis = getattr(app.state, "redis", None)
            if redis is not None:
                first_count = int(await redis.get(f"rl:incident:{orgs[0]}") or 0)
                second_count = int(await redis.get(f"rl:incident:{orgs[1]}") or 0)
                assert first_count == 3
                assert second_count == 1
        finally:
            for user_id in users:
                await _wipe(user_id)
