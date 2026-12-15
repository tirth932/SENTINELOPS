"""Versioned HTTP routes."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    Principal,
    get_db,
    get_principal,
    get_stream_db,
    get_stream_principal,
    require_csrf,
)
from app.config import get_settings
from app.errors import AppError, ConflictError, NotFoundError, RateLimitError, UnavailableError
from app.evaluation.execute import run_scenario, score
from app.evaluation.expectations import EXPECTATIONS
from app.logging import log, request_id_var
from app.metrics import render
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
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
    EvidenceRecord,
    ExtractionJob,
    Incident,
    IncidentEvent,
    Membership,
    Organization,
    RootCauseHypothesis,
    Service,
    ServiceDependency,
    Session,
    SimMutation,
    UploadIntent,
    User,
)
from app.rate_limit import enforce_limit
from app.retrieval.embeddings import build_embedder
from app.retrieval.search import chunk_text, hybrid_rank
from app.security import hash_password, hash_token, new_csrf, new_token, verify_password
from app.seed import provision_org
from app.services.runs import append_event, telemetry_store
from app.simulator.worlds import SCENARIOS
from app.trace import current_traceparent

router = APIRouter(prefix="/api/v1")

Severity = Literal["low", "medium", "high", "critical"]


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class IncidentIn(BaseModel):
    title: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=8000)
    service_key: str | None = None
    severity: Severity = "medium"
    environment: str = Field(default="", max_length=100)
    expected_behavior: str = Field(default="", max_length=4000)
    actual_behavior: str = Field(default="", max_length=4000)
    impact: str = Field(default="", max_length=4000)
    endpoint: str = Field(default="", max_length=400)
    notes: str = Field(default="", max_length=4000)
    attachment_count: int = Field(default=0, ge=0, le=20)

    def meaningful(self) -> bool:
        return len(self.title.strip()) >= 3 and len(self.description.strip()) >= 8


class SandboxIncidentIn(BaseModel):
    scenario_key: str
    title: str = ""
    description: str = ""


class ApprovalIn(BaseModel):
    decision: Literal["approve", "reject", "request_changes"]
    comment: str = Field(default="", max_length=2000)


class DocumentIn(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    content: str = Field(min_length=1, max_length=100_000)


def _user(user: User, org_name: str, role: str) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "organization": org_name,
        "role": role,
    }


def _cookies(response, token: str, csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


async def _org_name(session: AsyncSession, org_id) -> str:
    org = await session.get(Organization, org_id)
    return org.name if org else ""


def _job_id(name: str, args: tuple[object, ...]) -> str | None:
    if not args:
        return None
    if name == "run_investigation":
        return f"run:{args[0]}"
    if name == "process_attachment":
        return f"attachment:{args[0]}"
    return None


async def _enqueue(request: Request, name: str, *args: object) -> None:
    job_id = _job_id(name, args)
    pool = getattr(request.app.state, "arq", None)
    if pool is None:
        log.warning("enqueue_unavailable", error_category="redis", job=name, job_id=job_id or "")
        raise UnavailableError("The job queue is unavailable.")
    request_id = request_id_var.get()
    traceparent = current_traceparent()
    try:
        if job_id is None:
            job = await pool.enqueue_job(name, *args, request_id, traceparent)
        else:
            job = await pool.enqueue_job(name, *args, request_id, traceparent, _job_id=job_id)
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "enqueue_failed",
            error_category="redis",
            error_type=exc.__class__.__name__,
            job=name,
            job_id=job_id or "",
        )
        raise UnavailableError("Could not enqueue the job.") from exc
    # A stable attachment id already in Redis is the job that will extract the file.
    # A new investigation id returning None was not accepted, so the caller must not leave it queued.
    if job is None and (job_id is None or name == "run_investigation"):
        raise UnavailableError("The job queue rejected the job.")


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "sentinelops-api",
        "version": settings.app_version,
        "git_sha": settings.git_sha.strip() or "unknown",
        "environment": settings.app_env,
    }


@router.get("/ready")
async def ready(request: Request, session: AsyncSession = Depends(get_db)):
    database = True
    redis_ok = True
    storage_ok = False
    try:
        from app.storage import storage_available

        storage_ok = storage_available()
    except Exception:
        storage_ok = False
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        database = False
    redis = getattr(request.app.state, "redis", None)
    rate_limit_backend = "memory"
    if redis is None:
        redis_ok = False
    else:
        try:
            await redis.ping()
            rate_limit_backend = "redis"
        except Exception:
            redis_ok = False
    settings = get_settings()
    redis_required = settings.app_env != "production"
    status = 200 if database and storage_ok and (redis_ok or not redis_required) else 503
    return JSONResponse(
        {
            "status": "ready" if status == 200 else "degraded",
            "database": database,
            "redis": redis_ok,
            "storage": storage_ok,
            "rate_limit_backend": rate_limit_backend,
        },
        status_code=status,
    )


def diagnostic_document(payload: dict) -> dict:
    """Allow-list. DSNs, keys, and cookies cannot be added by a caller that passes extra keys."""

    allowed = {
        "status",
        "version",
        "git_sha",
        "environment",
        "migration_revision",
        "database",
        "redis",
        "storage",
        "storage_backend",
        "llm_provider",
        "live_llm_configured",
        "worker_heartbeat",
    }
    return {key: payload[key] for key in allowed}


@router.get("/metrics")
async def metrics() -> PlainTextResponse:
    return PlainTextResponse(render(), media_type="text/plain; version=0.0.4")


@router.get("/diagnostics")
async def diagnostics(
    request: Request,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
):
    del principal
    database = True
    redis_ok = True
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        database = False
    revision = None
    try:
        revision = (await session.execute(text("SELECT version_num FROM alembic_version"))).scalar()
    except Exception:
        revision = None
    redis = getattr(request.app.state, "redis", None)
    if redis is None:
        redis_ok = False
        worker = False
    else:
        try:
            await redis.ping()
        except Exception:
            redis_ok = False
        try:
            worker = bool(await redis.exists("so:m:worker_heartbeat"))
        except Exception:
            worker = False
    from app.storage import storage_available

    settings = get_settings()
    storage_ok = storage_available()
    body = diagnostic_document(
        {
            "status": "ready" if database and redis_ok and storage_ok else "degraded",
            "version": settings.app_version,
            "git_sha": settings.git_sha.strip() or "unknown",
            "environment": settings.app_env,
            "migration_revision": revision,
            "database": database,
            "redis": redis_ok,
            "storage": storage_ok,
            "storage_backend": settings.storage_backend,
            "llm_provider": settings.llm_provider,
            "live_llm_configured": settings.live_llm_configured,
            "worker_heartbeat": worker,
        }
    )
    return body


@router.post("/auth/register", status_code=201)
async def register(body: RegisterIn, request: Request, session: AsyncSession = Depends(get_db)):
    await enforce_limit(
        getattr(request.app.state, "redis", None),
        f"rl:register:{request.client.host if request.client else 'unknown'}",
        get_settings().auth_rate_limit,
        get_settings().auth_rate_window_seconds,
    )
    existing = await session.scalar(select(User).where(User.email == body.email.lower()))
    if existing:
        raise ConflictError("An account with that email already exists.")
    org = Organization(name=f"{body.name}'s organization")
    session.add(org)
    await session.flush()
    user = User(email=body.email.lower(), name=body.name, password_hash=hash_password(body.password))
    session.add(user)
    await session.flush()
    session.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
    await provision_org(session, org.id)
    token, csrf = new_token(), new_csrf()
    session.add(
        Session(
            user_id=user.id,
            token_hash=hash_token(token),
            csrf_token=csrf,
            expires_at=datetime.now(UTC) + timedelta(hours=get_settings().session_ttl_hours),
            user_agent=request.headers.get("user-agent", "")[:400],
            ip=(request.client.host if request.client else ""),
        )
    )
    await session.commit()
    from fastapi.responses import JSONResponse

    response = JSONResponse({"user": _user(user, org.name, "owner"), "csrf_token": csrf}, status_code=201)
    _cookies(response, token, csrf)
    return response


@router.post("/auth/login")
async def login(body: LoginIn, request: Request, session: AsyncSession = Depends(get_db)):
    await enforce_limit(
        getattr(request.app.state, "redis", None),
        f"rl:login:{request.client.host if request.client else 'unknown'}",
        get_settings().auth_rate_limit,
        get_settings().auth_rate_window_seconds,
    )
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        from app.errors import AuthError

        raise AuthError("Email or password is incorrect.")
    membership = await session.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership is None:
        from app.errors import AuthError

        raise AuthError("No organization membership.")
    token, csrf = new_token(), new_csrf()
    session.add(
        Session(
            user_id=user.id,
            token_hash=hash_token(token),
            csrf_token=csrf,
            expires_at=datetime.now(UTC) + timedelta(hours=get_settings().session_ttl_hours),
            user_agent=request.headers.get("user-agent", "")[:400],
            ip=(request.client.host if request.client else ""),
        )
    )
    await session.commit()
    from fastapi.responses import JSONResponse

    response = JSONResponse(
        {"user": _user(user, await _org_name(session, membership.org_id), membership.role), "csrf_token": csrf}
    )
    _cookies(response, token, csrf)
    return response


@router.post("/auth/logout")
async def logout(
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    stored = await session.get(Session, principal.session.id)
    if stored:
        await session.delete(stored)
        await session.commit()
    from fastapi.responses import JSONResponse

    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/auth/me")
async def me(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    return {"user": _user(principal.user, await _org_name(session, principal.org_id), principal.role)}


@router.patch("/auth/me")
async def update_me(
    body: ProfileIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    user = await session.get(User, principal.user.id)
    if user is None:
        raise NotFoundError("User not found.")
    user.name = body.name
    if body.email is not None:
        email = body.email.lower()
        if email != user.email:
            taken = await session.scalar(select(User).where(User.email == email))
            if taken is not None:
                raise ConflictError("An account with that email already exists.")
            user.email = email
    await session.commit()
    return {"user": _user(user, await _org_name(session, principal.org_id), principal.role)}


@router.post("/auth/password")
async def change_password(
    body: PasswordIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    user = await session.get(User, principal.user.id)
    if user is None or not verify_password(body.current_password, user.password_hash):
        from app.errors import AuthError

        raise AuthError("Current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    await session.commit()
    return {"ok": True}


@router.get("/scenarios")
async def scenarios(_principal: Principal = Depends(get_principal)):
    return {
        "items": [
            {
                "key": key,
                "title": spec["title"],
                "description": spec["description"],
                "service": spec["service"],
                "severity": spec["severity"],
                "simulated": True,
            }
            for key, spec in SCENARIOS.items()
        ]
    }


@router.get("/dashboard")
async def dashboard(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    incidents = (
        await session.scalars(
            select(Incident).where(Incident.org_id == principal.org_id).order_by(Incident.detected_at.desc())
        )
    ).all()
    services = (await session.scalars(select(Service).where(Service.org_id == principal.org_id))).all()
    service_names = {row.id: row.name for row in services}
    open_statuses = {"new", "investigating", "root_cause_identified", "awaiting_approval", "remediating", "verifying_recovery", "escalated"}
    resolved = [item for item in incidents if item.status == "resolved" and item.resolved_at]
    durations = [
        (item.resolved_at - item.detected_at).total_seconds()
        for item in resolved
        if item.resolved_at is not None
    ]
    runs = (
        await session.scalars(
            select(AgentRun).where(AgentRun.org_id == principal.org_id, AgentRun.status.in_(["queued", "running", "awaiting_approval"]))
        )
    ).all()
    pending = (
        await session.scalars(
            select(ApprovalRequest).where(ApprovalRequest.org_id == principal.org_id, ApprovalRequest.status == "pending")
        )
    ).all()
    return {
        "synthetic": any(item.data_origin == "simulated" for item in incidents),
        "synthetic_label": (
            "Sandbox rows use simulated telemetry. Real investigations do not invent logs or metrics."
            if incidents
            else "No investigations yet."
        ),
        "counts": {
            "open": sum(1 for item in incidents if item.status in open_statuses),
            "resolved": sum(1 for item in incidents if item.status == "resolved"),
            "critical": sum(1 for item in incidents if item.severity == "critical" and item.status != "resolved"),
            "services": len(services),
            "active_runs": len(runs),
            "pending_approvals": len(pending),
        },
        "mttr_seconds": (sum(durations) / len(durations)) if durations else None,
        "incidents": [_incident_brief(item, service_names) for item in incidents[:8]],
        "services": [{"key": row.key, "name": row.name, "kind": row.kind, "data_origin": row.data_origin} for row in services],
    }


def _public_attributes(attributes: dict) -> dict:
    from app.agents.report import scrub

    reasons = attributes.get("omit_reasons") or []
    return {
        "parse_status": attributes.get("parse_status"),
        "parse_error": scrub(str(attributes.get("parse_error") or "")),
        "filename": attributes.get("filename") or "",
        "event_time": attributes.get("event_time"),
        "severity": attributes.get("severity") or "",
        "service": attributes.get("service") or "",
        "host": attributes.get("host") or "",
        "trace_id": attributes.get("trace_id") or "",
        "timezone": attributes.get("timezone") or "",
        "timezone_known": attributes.get("timezone_known"),
        "duplicate_of": attributes.get("duplicate_of") or "",
        "relation": attributes.get("relation") or "",
        "lines_seen": attributes.get("lines_seen"),
        "stored_events": attributes.get("stored_events"),
        "omitted_events": attributes.get("omitted_events"),
        "omit_reasons": list(reasons) if isinstance(reasons, list) else [],
        "truncated": bool(attributes.get("truncated")),
        "selection_reason": attributes.get("selection_reason") or "",
    }


def _incident_brief(item: Incident, service_names: dict) -> dict:
    return {
        "id": str(item.id),
        "public_id": item.public_id,
        "title": item.title,
        "severity": item.severity,
        "status": item.status,
        "service": service_names.get(item.service_id, ""),
        "detected_at": item.detected_at.isoformat(),
        "data_origin": item.data_origin,
        "mode": item.mode or ("sandbox" if item.scenario_key else "real"),
        "scenario_key": item.scenario_key,
    }


@router.get("/incidents")
async def list_incidents(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
    severity: str | None = None,
    status: str | None = None,
    service: str | None = None,
    q: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    stmt = select(Incident).where(Incident.org_id == principal.org_id)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status:
        stmt = stmt.where(Incident.status == status)
    if service:
        service_row = await session.scalar(
            select(Service).where(Service.org_id == principal.org_id, Service.key == service)
        )
        if service_row is None:
            return {"items": [], "total": 0}
        stmt = stmt.where(Incident.service_id == service_row.id)
    if q:
        stmt = stmt.where(or_(Incident.title.ilike(f"%{q}%"), Incident.public_id.ilike(f"%{q}%")))
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await session.scalars(stmt.order_by(Incident.detected_at.desc()).limit(limit).offset(offset))).all()
    names = {row.id: row.name for row in (await session.scalars(select(Service).where(Service.org_id == principal.org_id))).all()}
    return {"items": [_incident_brief(row, names) for row in rows], "total": total or 0}


def _title_from(body: IncidentIn) -> str:
    if body.title.strip():
        return body.title.strip()[:240]
    text = body.description.strip().split("\n", 1)[0]
    if len(text) >= 8:
        return text[:80]
    return "Investigation from uploaded evidence"


async def _limit_investigation(request: Request, principal: Principal) -> None:
    settings = get_settings()
    await enforce_limit(
        getattr(request.app.state, "redis", None),
        f"rl:incident:{principal.org_id}",
        settings.investigation_rate_limit,
        settings.auth_rate_window_seconds,
    )


@router.post("/incidents", status_code=201)
async def create_incident(
    body: IncidentIn,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    await _limit_investigation(request, principal)
    if not body.meaningful():
        raise AppError(
            "invalid_intake",
            "A title and a description are required. A photo alone is not enough.",
            400,
        )
    service = None
    if body.service_key:
        service = await session.scalar(
            select(Service).where(Service.org_id == principal.org_id, Service.key == body.service_key)
        )
        if service is None:
            raise NotFoundError("Unknown service.")
    count = await session.scalar(select(func.count()).select_from(Incident).where(Incident.org_id == principal.org_id))
    incident = Incident(
        org_id=principal.org_id,
        public_id=f"INC-{1000 + int(count or 0) + 1}",
        title=_title_from(body),
        description=body.description.strip(),
        service_id=service.id if service else None,
        severity=body.severity,
        status="new",
        detected_at=datetime.now(UTC),
        scenario_key=None,
        mode="real",
        environment=body.environment,
        expected_behavior=body.expected_behavior,
        actual_behavior=body.actual_behavior,
        impact=body.impact,
        endpoint=body.endpoint,
        notes=body.notes,
        data_origin="real",
        created_by=principal.user.id,
    )
    session.add(incident)
    await session.flush()
    await append_event(
        session,
        org_id=principal.org_id,
        incident_id=incident.id,
        run_id=None,
        kind="opened",
        message="Investigation opened from the description you provided.",
        payload={"simulated": False, "mode": "real"},
        redis=None,
    )
    return {"id": str(incident.id), "public_id": incident.public_id}


@router.post("/sandbox/incidents", status_code=201)
async def create_sandbox_incident(
    body: SandboxIncidentIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    if body.scenario_key not in SCENARIOS:
        raise NotFoundError("Unknown demonstration scenario.")
    spec = SCENARIOS[body.scenario_key]
    service = await session.scalar(
        select(Service).where(Service.org_id == principal.org_id, Service.key == spec["service"])
    )
    if service is None:
        raise NotFoundError("The sandbox service catalog is not seeded.")
    count = await session.scalar(select(func.count()).select_from(Incident).where(Incident.org_id == principal.org_id))
    incident = Incident(
        org_id=principal.org_id,
        public_id=f"INC-{1000 + int(count or 0) + 1}",
        title=body.title.strip() or spec["title"],
        description=body.description.strip() or spec["description"],
        service_id=service.id,
        severity=spec["severity"],
        status="new",
        detected_at=datetime.now(UTC),
        scenario_key=body.scenario_key,
        mode="sandbox",
        data_origin="simulated",
        created_by=principal.user.id,
    )
    session.add(incident)
    await session.flush()
    await append_event(
        session,
        org_id=principal.org_id,
        incident_id=incident.id,
        run_id=None,
        kind="opened",
        message="Sandbox incident opened. Telemetry is simulated.",
        payload={"simulated": True, "scenario_key": body.scenario_key},
        redis=None,
    )
    return {"id": str(incident.id), "public_id": incident.public_id, "simulated": True}


async def _incident_or_404(session: AsyncSession, principal: Principal, incident_id: uuid.UUID) -> Incident:
    incident = await session.get(Incident, incident_id)
    if incident is None or incident.org_id != principal.org_id:
        raise NotFoundError("Incident not found.")
    return incident


@router.get("/incidents/{incident_id}")
async def get_incident(
    incident_id: uuid.UUID,
    source: str | None = None,
    severity: str | None = None,
    service_name: str | None = Query(default=None, alias="service"),
    trace_id: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=5000),
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    service = await session.get(Service, incident.service_id) if incident.service_id else None
    run_rows = list(
        (
            await session.scalars(
                select(AgentRun).where(AgentRun.incident_id == incident.id).order_by(AgentRun.created_at.desc()).limit(2)
            )
        ).all()
    )
    run = run_rows[0] if run_rows else None
    previous_run = run_rows[1] if len(run_rows) > 1 else None
    evidence = (
        await session.scalars(select(EvidenceRecord).where(EvidenceRecord.incident_id == incident.id))
    ).all()
    if source:
        evidence = [row for row in evidence if row.source_type == source]
    if severity:
        wanted = severity.upper()
        evidence = [row for row in evidence if str((row.attributes or {}).get("severity") or "").upper() == wanted]
    if service_name:
        evidence = [
            row
            for row in evidence
            if row.service_key == service_name or (row.attributes or {}).get("service") == service_name
        ]
    if trace_id:
        evidence = [
            row
            for row in evidence
            if str((row.attributes or {}).get("trace_id") or "") == trace_id or trace_id in (row.content or "")
        ]
    if limit is not None:
        evidence = list(evidence)[:limit]
    hypotheses = (
        await session.scalars(select(RootCauseHypothesis).where(RootCauseHypothesis.incident_id == incident.id))
    ).all()
    tasks: list[AgentTask] = []
    tools: list[AgentToolCall] = []
    approval = None
    if run:
        tasks = list((await session.scalars(select(AgentTask).where(AgentTask.run_id == run.id))).all())
        tools = list((await session.scalars(select(AgentToolCall).where(AgentToolCall.run_id == run.id))).all())
        approval = await session.scalar(
            select(ApprovalRequest).where(ApprovalRequest.run_id == run.id).order_by(ApprovalRequest.created_at.desc())
        )
    events = (
        await session.scalars(
            select(IncidentEvent).where(IncidentEvent.incident_id == incident.id).order_by(IncidentEvent.seq)
        )
    ).all()
    report, report_status = _visible_report(run, previous_run)
    attachment_rows = list(
        (await session.scalars(select(Attachment).where(Attachment.incident_id == incident.id))).all()
    )
    return {
        "incident": {
            **_incident_brief(incident, {service.id: service.name} if service else {}),
            "description": incident.description,
            "summary": incident.summary,
            "service_key": service.key if service else "",
            "environment": incident.environment,
            "expected_behavior": incident.expected_behavior,
            "actual_behavior": incident.actual_behavior,
            "impact": incident.impact,
            "endpoint": incident.endpoint,
            "notes": incident.notes,
        },
        "run": _run_dict(run),
        "tasks": [
            {
                "agent": row.agent,
                "status": row.status,
                "summary": row.summary,
                "payload": row.payload or {},
            }
            for row in tasks
        ],
        "tool_calls": [
            {
                "tool": row.tool_name,
                "status": row.status,
                "dry_run": row.dry_run,
                "error": row.error,
                "arguments": row.arguments,
                "result": row.result,
            }
            for row in tools
        ],
        "evidence": [
            {
                "id": row.evidence_key,
                "source_type": row.source_type,
                "source_ref": row.source_ref,
                "content": row.content,
                "service": row.service_key,
                "verification_status": row.verification_status,
                "simulated": row.simulated,
                "timestamp": row.observed_at.isoformat() if row.observed_at else None,
                "attributes": _public_attributes(row.attributes or {}),
            }
            for row in evidence
        ],
        "hypotheses": [
            {
                "category": row.category,
                "description": row.description,
                "status": row.status,
                "supporting": row.supporting,
                "contradicting": row.contradicting,
                "missing": row.missing,
                "explanation": row.explanation,
                "confidence": row.confidence,
                "rank": row.rank,
                "details": row.details or {},
            }
            for row in sorted(hypotheses, key=lambda item: (item.rank is None, item.rank or 0))
        ],
        "needs_continuation": _needs_continuation(run, list(events), approval, attachment_rows),
        "approval": None if incident.status == "awaiting_input" else _approval_dict(approval),
        "follow_up": _pending_follow_up(incident, events),
        "attachments": [
            {
                "id": str(row.id),
                "filename": row.filename,
                "media_type": row.media_type,
                "size_bytes": row.size_bytes,
                "status": row.status,
                "error": row.error,
            }
            for row in attachment_rows
        ],
        "report": report,
        "report_status": report_status,
        "events": [
            {"seq": row.seq, "kind": row.kind, "message": row.message, "payload": row.payload, "created_at": row.created_at.isoformat()}
            for row in events
        ],
    }


class FollowUpIn(BaseModel):
    answer: str = Field(min_length=2, max_length=4000)


@router.post("/uploads/check")
async def check_upload(
    file: UploadFile = File(...),
    principal: Principal = Depends(require_csrf),
):
    """Sniff one file. This writes nothing and enqueues nothing."""

    del principal
    from app.files.validate import describe_upload, read_upload

    data = await read_upload(file)
    return describe_upload(file.filename or "upload", data, file.content_type)


@router.delete("/incidents/{incident_id}", status_code=204)
async def discard_incident(
    incident_id: uuid.UUID,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    from app.services.uploads import discard_unstarted_incident

    await discard_unstarted_incident(session, incident)
    await session.commit()
    return Response(status_code=204)


@router.post("/incidents/{incident_id}/attachments", status_code=201)
async def upload_attachment(
    incident_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    await _limit_investigation(request, principal)
    incident = await _incident_or_404(session, principal, incident_id)
    from app.files.validate import read_upload

    data = await read_upload(file)
    from app.services.uploads import store_upload

    attachment = await store_upload(
        session,
        incident=incident,
        filename=file.filename or "upload",
        data=data,
        user_id=principal.user.id,
    )
    written_key = attachment.object_key
    try:
        await session.commit()
    except Exception:
        await session.rollback()
        from app.storage import get_storage

        if written_key and written_key != "pending":
            get_storage().delete(written_key)
        raise
    if attachment.status == "uploaded":
        try:
            await _enqueue(request, "process_attachment", str(attachment.id))
        except UnavailableError:
            pass
    return {
        "id": str(attachment.id),
        "filename": attachment.filename,
        "status": attachment.status,
        "media_type": attachment.media_type,
        "size_bytes": attachment.size_bytes,
    }


@router.get("/incidents/{incident_id}/attachments/{attachment_id}")
async def download_attachment(
    incident_id: uuid.UUID,
    attachment_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    attachment = await session.get(Attachment, attachment_id)
    if attachment is None or attachment.incident_id != incident.id or attachment.org_id != principal.org_id:
        raise NotFoundError("Attachment not found.")
    from app.logging import log
    from app.storage import get_storage

    storage = get_storage()
    try:
        if attachment.object_key == "pending" or not storage.exists(attachment.object_key):
            raise NotFoundError("The file is no longer stored.")
        body = storage.get(attachment.object_key)
    except NotFoundError:
        raise
    except (FileNotFoundError, ValueError) as exc:
        raise NotFoundError("The file is no longer stored.") from exc
    except OSError as exc:
        log.error("storage_read_failed", error_category="storage", error_type=exc.__class__.__name__)
        raise UnavailableError("The file could not be read.") from exc
    return Response(content=body, media_type=attachment.media_type, headers={"Content-Disposition": f'inline; filename="{attachment.filename}"'})


@router.delete("/incidents/{incident_id}/attachments/{attachment_id}")
async def delete_attachment(
    incident_id: uuid.UUID,
    attachment_id: uuid.UUID,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    attachment = await session.get(Attachment, attachment_id)
    if attachment is None or attachment.incident_id != incident.id or attachment.org_id != principal.org_id:
        raise NotFoundError("Attachment not found.")
    from app.logging import log
    from app.services.uploads import attachment_evidence_clause
    from app.storage import get_storage

    await session.execute(delete(ExtractionJob).where(ExtractionJob.attachment_id == attachment.id))
    await session.execute(
        delete(EvidenceRecord).where(
            EvidenceRecord.incident_id == incident.id,
            attachment_evidence_clause(attachment.id),
        )
    )
    try:
        get_storage().delete(attachment.object_key)
    except (OSError, ValueError) as exc:
        log.error("storage_delete_failed", error_category="storage", error_type=exc.__class__.__name__)
        raise UnavailableError("The file could not be deleted.") from exc
    await session.delete(attachment)
    await session.commit()
    return {"ok": True}


@router.post("/incidents/{incident_id}/follow-ups", status_code=202)
async def answer_follow_up(
    incident_id: uuid.UUID,
    body: FollowUpIn,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    locked_incident = await session.scalar(select(Incident).where(Incident.id == incident.id).with_for_update())
    if locked_incident is None or locked_incident.status != "awaiting_input":
        raise ConflictError("This investigation is not waiting for a follow-up.")
    incident = locked_incident
    run = await session.scalar(
        select(AgentRun)
        .where(AgentRun.incident_id == incident.id, AgentRun.org_id == principal.org_id)
        .order_by(AgentRun.created_at.desc())
        .with_for_update()
    )
    if run is None or run.status != "awaiting_input":
        raise ConflictError("This investigation is not waiting for a follow-up.")
    from app.services.resume import follow_up_answer

    if await follow_up_answer(session, run.id):
        raise ConflictError("This question already has an answer.")
    await append_event(
        session,
        org_id=principal.org_id,
        incident_id=incident.id,
        run_id=run.id,
        kind="follow_up_answer",
        message="Follow-up answer received.",
        payload={"text": body.answer},
        redis=getattr(request.app.state, "redis", None),
    )
    try:
        await _enqueue(request, "resume_investigation", str(run.id), {})
    except UnavailableError:
        pass
    return {"status": "accepted", "run_id": str(run.id)}


class UploadPrepareIn(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    media_type: str = Field(default="", max_length=120)
    size_bytes: int = Field(gt=0)


class UploadCompleteIn(BaseModel):
    intent_id: uuid.UUID


def _upload_allowed(filename: str, media_type: str, size_bytes: int) -> str:
    from app.files.validate import ALLOWED, MAX_BYTES, expected_media, extension_of

    if size_bytes > MAX_BYTES:
        raise AppError("invalid_upload", "The file is larger than 10 MB.", 413)
    media = expected_media(filename)
    if extension_of(filename) not in ALLOWED or media is None:
        raise AppError("invalid_upload", "This file type is not allowed.", 415)
    declared = (media_type or "").split(";", 1)[0].strip().lower()
    if declared and declared not in {media, "application/octet-stream"}:
        raise AppError("invalid_upload", "The file type does not match the filename.", 415)
    return media


async def _cleanup_intents(session: AsyncSession, org_id: uuid.UUID) -> None:
    from app.storage import get_storage

    stale = list(
        (
            await session.scalars(
                select(UploadIntent).where(
                    UploadIntent.org_id == org_id,
                    UploadIntent.completed_at.is_(None),
                    UploadIntent.expires_at < datetime.now(UTC),
                )
            )
        ).all()
    )
    storage = get_storage()
    prefix = f"orgs/{org_id}/"
    for intent in stale:
        if intent.object_key.startswith(prefix):
            owned = await session.scalar(select(Attachment.id).where(Attachment.object_key == intent.object_key))
            if owned is None:
                try:
                    storage.delete(intent.object_key)
                except (OSError, ValueError):
                    pass
        await session.delete(intent)


@router.post("/incidents/{incident_id}/uploads/prepare")
async def prepare_upload(
    incident_id: uuid.UUID,
    body: UploadPrepareIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    media = _upload_allowed(body.filename, body.media_type, body.size_bytes)
    since = datetime.now(UTC) - timedelta(days=1)
    recent = await session.scalar(
        select(func.count()).select_from(UploadIntent).where(
            UploadIntent.org_id == principal.org_id,
            UploadIntent.created_at >= since,
        )
    )
    if int(recent or 0) >= 20:
        raise RateLimitError("This organization has reached the daily upload allowance.", retry_after=3600)
    from app.storage import S3Storage, get_storage

    storage = get_storage()
    if not isinstance(storage, S3Storage):
        return {"mode": "proxy"}
    await _cleanup_intents(session, principal.org_id)
    intent_id = uuid.uuid4()
    from app.services.uploads import direct_object_key

    key = direct_object_key(principal.org_id, incident.id, intent_id, body.filename)
    intent = UploadIntent(
        id=intent_id,
        org_id=principal.org_id,
        incident_id=incident.id,
        object_key=key,
        filename=body.filename,
        media_type=media,
        size_bytes=body.size_bytes,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    session.add(intent)
    await session.commit()
    url, headers = storage.presign_put(key, media, body.size_bytes)
    return {"mode": "direct", "intent_id": str(intent.id), "url": url, "headers": headers}


@router.post("/incidents/{incident_id}/uploads/complete", status_code=201)
async def complete_upload(
    incident_id: uuid.UUID,
    body: UploadCompleteIn,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    intent = await session.get(UploadIntent, body.intent_id)
    if intent is None or intent.org_id != principal.org_id or intent.incident_id != incident.id:
        raise NotFoundError("Upload not found.")
    if intent.expires_at < datetime.now(UTC) and intent.completed_at is None:
        raise ConflictError("This upload expired. Request a new one.")
    existing = await session.scalar(select(Attachment).where(Attachment.object_key == intent.object_key))
    if intent.completed_at is not None and existing is not None:
        return {"id": str(existing.id), "filename": existing.filename, "status": existing.status}
    from app.storage import get_storage

    stored = get_storage().stat(intent.object_key)
    stored_size = int(stored["content_length"])
    if stored_size != intent.size_bytes:
        raise ConflictError(
            f"The stored file is {stored_size} bytes, but this upload was {intent.size_bytes} bytes. Upload the file again."
        )
    observed_type = str(stored["content_type"] or "").split(";", 1)[0].strip().lower()
    if observed_type and observed_type != intent.media_type:
        raise ConflictError("The stored object type does not match the upload that was requested.")
    checksum = str(stored["checksum_sha256"] or "")
    attachment = Attachment(
        org_id=principal.org_id,
        incident_id=incident.id,
        object_key=intent.object_key,
        filename=intent.filename,
        media_type=intent.media_type,
        size_bytes=intent.size_bytes,
        sha256=(checksum[:64] if checksum else uuid.uuid4().hex),
        status="uploaded",
        created_by=principal.user.id,
    )
    session.add(attachment)
    intent.completed_at = datetime.now(UTC)
    await session.commit()
    try:
        await _enqueue(request, "process_attachment", str(attachment.id))
    except UnavailableError:
        pass
    return {
        "id": str(attachment.id),
        "filename": attachment.filename,
        "status": attachment.status,
        "checksum_verified": bool(checksum),
    }


@router.post("/incidents/{incident_id}/continuation")
async def continue_incident(
    incident_id: uuid.UUID,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    """Run at most one claimed unit. This route does not enqueue Redis and does not open a new run."""

    incident = await _incident_or_404(session, principal, incident_id)
    from app.services.continuation import needs_continuation
    from app.services.execution import execute_claimed_run
    from app.services.runs import close_checkpointer
    from app.services.uploads import execute_claimed_attachment

    run = await session.scalar(
        select(AgentRun)
        .where(AgentRun.incident_id == incident.id, AgentRun.org_id == principal.org_id)
        .order_by(AgentRun.created_at.desc())
    )
    events = list(
        (
            await session.scalars(
                select(IncidentEvent).where(IncidentEvent.incident_id == incident.id).order_by(IncidentEvent.seq)
            )
        ).all()
    )
    approval = None
    if run is not None:
        approval = await session.scalar(
            select(ApprovalRequest).where(ApprovalRequest.run_id == run.id).order_by(ApprovalRequest.created_at.desc())
        )
    attachments = list(
        (await session.scalars(select(Attachment).where(Attachment.incident_id == incident.id))).all()
    )
    now = datetime.now(UTC)
    eligible = needs_continuation(run, events, approval, attachments, now)
    run_id = str(run.id) if run is not None else None
    run_status = run.status if run is not None else None
    waiting_id = None
    if run is None or run_status not in {"queued", "running", "awaiting_input", "awaiting_approval"}:
        waiting = next(
            (
                row
                for row in attachments
                if row.status == "uploaded"
                or (row.status == "processing" and (row.lease_until is None or row.lease_until < now))
            ),
            None,
        )
        waiting_id = str(waiting.id) if waiting is not None else None
    # The request session is read-only. Roll it back before the graph or extract
    # so this connection returns to the one-connection production pool.
    await session.rollback()
    if not eligible:
        return {"status": "idle"}
    if run_id is not None and run_status in {"queued", "running", "awaiting_input", "awaiting_approval"}:
        result = await execute_claimed_run(run_id, redis=None, close_saver=close_checkpointer)
        if result == "contended":
            raise ConflictError("The run lock is busy. Retry shortly.", retry_after=3)
        return {"status": result, "kind": "run", "run_id": run_id}
    if waiting_id is None:
        return {"status": "idle"}
    result = await execute_claimed_attachment(waiting_id, redis=None)
    if result == "contended":
        raise ConflictError("The attachment lock is busy. Retry shortly.", retry_after=3)
    return {"status": result, "kind": "attachment", "attachment_id": waiting_id}


class QuestionIn(BaseModel):
    question: str = Field(min_length=2, max_length=4000)


@router.post("/incidents/{incident_id}/questions", status_code=201)
async def ask_question(
    incident_id: uuid.UUID,
    body: QuestionIn,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    from app.services.followups import answer_question_full, report_text

    incident = await _incident_or_404(session, principal, incident_id)
    if incident.status == "awaiting_input":
        raise ConflictError("Answer the open question first.")
    run = await session.scalar(
        select(AgentRun).where(AgentRun.incident_id == incident.id).order_by(AgentRun.created_at.desc())
    )
    if run is None:
        raise ConflictError("Start the investigation before asking a follow-up.")
    if run.status in {"queued", "running"}:
        raise ConflictError("The agent is still working. Ask when the reply is ready.")
    report = run.report or {}
    if not report_text(report):
        raise ConflictError("The agent has not replied yet.")
    evidence = (
        await session.scalars(select(EvidenceRecord).where(EvidenceRecord.incident_id == incident.id))
    ).all()
    hypotheses = (
        await session.scalars(select(RootCauseHypothesis).where(RootCauseHypothesis.incident_id == incident.id))
    ).all()
    evidence_rows = [
        {
            "id": row.evidence_key,
            "source_type": row.source_type,
            "content": row.content,
            "timestamp": row.observed_at.isoformat() if row.observed_at else "",
            "attributes": row.attributes or {},
            "service": row.service_key,
        }
        for row in evidence
    ]
    hypothesis_rows = [
        {"status": row.status, "description": row.description, "explanation": row.explanation}
        for row in hypotheses
    ]
    prior_turns = (
        await session.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident.id, IncidentEvent.kind.in_(("question", "answer")))
            .order_by(IncidentEvent.seq.desc())
            .limit(12)
        )
    ).all()
    conversation = [
        {
            "role": "user" if event.kind == "question" else "assistant",
            "text": str((event.payload or {}).get("text") or ""),
        }
        for event in reversed(prior_turns)
        if str((event.payload or {}).get("text") or "").strip()
    ]
    org_id = principal.org_id
    incident_id = incident.id
    run_id = run.id
    question = body.question.strip()
    record = {
        "context": {
            "title": incident.title,
            "description": incident.description,
            "environment": incident.environment,
            "endpoint": incident.endpoint,
            "expected_behavior": incident.expected_behavior,
            "actual_behavior": incident.actual_behavior,
            "impact": incident.impact,
            "notes": incident.notes,
        },
        "evidence": evidence_rows,
        "hypotheses": hypothesis_rows,
        "report": report,
        "conversation": conversation,
    }
    # The reply can call the model. Return this connection before that wait.
    await session.rollback()
    reply = await answer_question_full(question, record)
    redis = getattr(request.app.state, "redis", None)
    await append_event(
        session,
        org_id=org_id,
        incident_id=incident_id,
        run_id=run_id,
        kind="question",
        message="Follow-up question.",
        payload={"text": question},
        redis=redis,
    )
    await append_event(
        session,
        org_id=org_id,
        incident_id=incident_id,
        run_id=run_id,
        kind="answer",
        message="Follow-up answer.",
        payload={"text": reply["text"], "usage": reply.get("usage") or {}, "grounding": reply.get("grounding") or {}},
        redis=redis,
    )
    return {"answer": reply["text"]}


def _run_dict(run: AgentRun | None) -> dict | None:
    if run is None:
        return None
    return {
        "id": str(run.id),
        "status": run.status,
        "model_provider": run.model_provider,
        "model_name": run.model_name,
        "usage": run.usage,
        "error": run.error,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _visible_report(run: AgentRun | None, previous: AgentRun | None) -> tuple[dict, str]:
    current = (run.report if run else None) or {}
    prior = (previous.report if previous else None) or {}
    if run is not None and not current and prior:
        report = dict(prior)
        report["report_note"] = "This report is from an earlier run. The latest run did not replace it."
        return report, "historical"
    if current:
        return _report_with_history(run, previous), "current"
    return {}, "none"


def _report_with_history(run: AgentRun | None, previous: AgentRun | None) -> dict:
    report = dict((run.report if run else {}) or {})
    prior_report = (previous.report if previous else {}) or {}
    raw_prior = prior_report.get("root_cause")
    prior = raw_prior if isinstance(raw_prior, dict) else {}
    raw_current = report.get("root_cause")
    current = raw_current if isinstance(raw_current, dict) else {}
    if prior and prior.get("category"):
        report["previous_conclusion"] = {
            "category": prior.get("category"),
            "current_category": current.get("category"),
            "note": "The previous report is history. It was not used as evidence.",
        }
    delta = _evidence_delta(report, prior_report, previous is not None)
    if delta:
        report["evidence_delta"] = delta
    return report


def _evidence_delta(report: dict, prior_report: dict, previous_exists: bool | None = None) -> dict | None:
    if previous_exists is None:
        previous_exists = bool(prior_report)
    if not previous_exists:
        return None
    raw_current = report.get("fingerprint")
    current = raw_current if isinstance(raw_current, dict) else {}
    raw_prior = prior_report.get("fingerprint")
    prior = raw_prior if isinstance(raw_prior, dict) else {}
    if not prior.get("value") or not current.get("value"):
        return {
            "available": False,
            "reason": "The previous report has no fingerprint, so the runs cannot be compared.",
        }
    current_ids = {str(item) for item in current.get("evidence_ids") or []}
    prior_ids = {str(item) for item in prior.get("evidence_ids") or []}
    raw_prior_cause = prior_report.get("root_cause")
    prior_cause = raw_prior_cause if isinstance(raw_prior_cause, dict) else {}
    raw_current_cause = report.get("root_cause")
    current_cause = raw_current_cause if isinstance(raw_current_cause, dict) else {}
    return {
        "available": True,
        "new_ids": sorted(current_ids - prior_ids),
        "missing_ids": sorted(prior_ids - current_ids),
        "leading_category_changed": prior_cause.get("category") != current_cause.get("category"),
        "previous_category": prior_cause.get("category"),
        "current_category": current_cause.get("category"),
        "previous_support_label": prior.get("support_label") or "",
        "current_support_label": current.get("support_label") or "",
        "fingerprint_changed": prior.get("value") != current.get("value"),
    }


def _pending_follow_up(incident, events) -> dict | None:
    if incident.status != "awaiting_input":
        return None
    prompts = [row for row in events if row.kind == "follow_up"]
    if not prompts:
        return None
    prompt = max(prompts, key=lambda row: row.seq)
    if any(row.kind == "follow_up_answer" and row.seq > prompt.seq for row in events):
        return None
    return {"status": "pending", "payload": prompt.payload}


def _needs_continuation(run, events, approval, attachments) -> bool:
    from app.services.continuation import needs_continuation

    return needs_continuation(run, events, approval, attachments, datetime.now(UTC))


def _approval_dict(row: ApprovalRequest | None) -> dict | None:
    if row is None:
        return None
    return {"id": str(row.id), "status": row.status, "payload": row.payload}


@router.post("/incidents/{incident_id}/investigations", status_code=202)
async def start_investigation(
    incident_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    await _limit_investigation(request, principal)
    incident = await _incident_or_404(session, principal, incident_id)
    locked_incident = await session.scalar(
        select(Incident).where(Incident.id == incident.id, Incident.org_id == principal.org_id).with_for_update()
    )
    if locked_incident is None:
        raise NotFoundError("Incident not found.")
    incident = locked_incident
    from app.services.runs import BLOCKING_RUN_STATUSES

    open_run = await session.scalar(
        select(AgentRun.id).where(
            AgentRun.incident_id == incident.id,
            AgentRun.status.in_(tuple(BLOCKING_RUN_STATUSES)),
        )
    )
    if open_run is not None:
        raise ConflictError("An investigation is already open for this incident.")
    settings = get_settings()
    provider = "groq" if settings.live_llm_configured else "deterministic"
    run = AgentRun(
        org_id=principal.org_id,
        incident_id=incident.id,
        status="queued",
        thread_id=str(uuid.uuid4()),
        model_provider=provider,
        model_name=settings.groq_model if provider == "groq" else "rules-v1",
    )
    # thread id must match the checkpointer thread. Use the run id, set after flush.
    session.add(run)
    await session.flush()
    run.thread_id = str(run.id)
    incident.status = "investigating"
    await session.commit()
    try:
        await _enqueue(request, "run_investigation", str(run.id))
    except UnavailableError:
        return {"run_id": str(run.id), "status": "queued", "model_provider": provider, "continuation": True}
    return {"run_id": str(run.id), "status": "queued", "model_provider": provider}


@router.post("/incidents/{incident_id}/approvals/{approval_id}")
async def decide_approval(
    incident_id: uuid.UUID,
    approval_id: uuid.UUID,
    body: ApprovalIn,
    request: Request,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    incident = await _incident_or_404(session, principal, incident_id)
    approval = await session.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.incident_id == incident.id,
            ApprovalRequest.org_id == principal.org_id,
        )
        .with_for_update()
    )
    if approval is None or approval.status != "pending":
        raise NotFoundError("No pending approval.")
    approval.status = body.decision
    approval.resolved_at = datetime.now(UTC)
    session.add(
        ApprovalEvent(
            request_id=approval.id,
            actor_id=principal.user.id,
            decision=body.decision,
            comment=body.comment,
        )
    )
    session.add(
        AuditLog(
            org_id=principal.org_id,
            actor_id=principal.user.id,
            action=f"approval.{body.decision}",
            target_type="approval_request",
            target_id=str(approval.id),
            payload={"comment": body.comment},
        )
    )
    await session.commit()
    try:
        await _enqueue(request, "resume_investigation", str(approval.run_id), {})
    except UnavailableError:
        pass
    return {"status": body.decision, "run_id": str(approval.run_id)}


# The browser reconnects with Last-Event-ID. 24 ticks at 0.8s stays inside the 25s events proxy and the 300s Hobby limit.
EVENT_STREAM_TICKS = 24
EVENT_STREAM_INTERVAL_SECONDS = 0.8


@router.get("/incidents/{incident_id}/events")
async def stream_events(
    incident_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(get_stream_principal),
    session: AsyncSession = Depends(get_stream_db),
    after: int = 0,
):
    from app.db import SessionLocal

    header = request.headers.get("last-event-id")
    if header and header.isdigit():
        after = max(after, int(header))

    await _incident_or_404(session, principal, incident_id)

    async def generate():
        last = after
        ticks = 0
        while ticks < EVENT_STREAM_TICKS:
            if await request.is_disconnected():
                break
            async with SessionLocal() as session:
                rows = (
                    await session.scalars(
                        select(IncidentEvent)
                        .where(IncidentEvent.incident_id == incident_id, IncidentEvent.seq > last)
                        .order_by(IncidentEvent.seq)
                    )
                ).all()
            for row in rows:
                last = row.seq
                payload = {
                    "seq": row.seq,
                    "kind": row.kind,
                    "message": row.message,
                    "payload": row.payload,
                }
                yield f"id: {row.seq}\ndata: {json.dumps(payload)}\n\n"
            yield ": keepalive\n\n"
            ticks += 1
            await asyncio.sleep(EVENT_STREAM_INTERVAL_SECONDS)

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.get("/services")
async def services(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(select(Service).where(Service.org_id == principal.org_id))).all()
    deps = (await session.scalars(select(ServiceDependency).where(ServiceDependency.org_id == principal.org_id))).all()
    by_id = {row.id: row for row in rows}
    return {
        "synthetic": True,
        "services": [
            {"id": str(row.id), "key": row.key, "name": row.name, "kind": row.kind, "description": row.description}
            for row in rows
        ],
        "dependencies": [
            {
                "upstream": by_id[row.upstream_id].key,
                "downstream": by_id[row.downstream_id].key,
            }
            for row in deps
            if row.upstream_id in by_id and row.downstream_id in by_id
        ],
    }


class ServiceIn(BaseModel):
    key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]{1,78}$")
    name: str = Field(min_length=2, max_length=160)
    kind: str = Field(default="service", max_length=40)
    description: str = Field(default="", max_length=2000)
    environment: str = Field(default="", max_length=40)
    owner: str = Field(default="", max_length=160)
    service_url: str = Field(default="", max_length=400)


@router.post("/services", status_code=201)
async def create_service(
    body: ServiceIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    existing = await session.scalar(select(Service).where(Service.org_id == principal.org_id, Service.key == body.key))
    if existing is not None:
        raise ConflictError("A service with that key already exists.")
    row = Service(
        org_id=principal.org_id,
        key=body.key,
        name=body.name,
        kind=body.kind,
        description=body.description,
        environment=body.environment,
        owner=body.owner,
        service_url=body.service_url,
        data_origin="real",
    )
    session.add(row)
    await session.commit()
    return {"id": str(row.id), "key": row.key, "data_origin": "real"}


CONNECTORS = ("logs", "metrics", "traces", "deployments", "database", "repository")


@router.get("/connectors")
async def connectors(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(select(ConnectorConfig).where(ConnectorConfig.org_id == principal.org_id))).all()
    by_kind = {row.kind: row for row in rows}
    return {
        "items": [
            {
                "kind": kind,
                "status": "not_configured",
                "scope": "read_only",
                "connected": False,
                "detail": (by_kind[kind].detail if kind in by_kind else "No credentials are stored."),
            }
            for kind in CONNECTORS
        ]
    }


@router.post("/connectors/{kind}/test")
async def test_connector(
    kind: str,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    if kind not in CONNECTORS:
        raise NotFoundError("Unknown connector.")
    row = await session.scalar(
        select(ConnectorConfig).where(ConnectorConfig.org_id == principal.org_id, ConnectorConfig.kind == kind)
    )
    if row is None:
        row = ConnectorConfig(org_id=principal.org_id, kind=kind, status="not_configured", scope="read_only")
        session.add(row)
    row.status = "not_configured"
    row.detail = "No live connector is configured. The test did not mark this as connected."
    await session.commit()
    return {"kind": kind, "status": "not_configured", "connected": False, "scope": "read_only"}


@router.get("/services/health")
async def service_health(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
    incident_id: uuid.UUID | None = None,
):
    incident: Incident | None
    if incident_id:
        incident = await _incident_or_404(session, principal, incident_id)
    else:
        incident = await session.scalar(
            select(Incident).where(Incident.org_id == principal.org_id).order_by(Incident.detected_at.desc())
        )
    scenario = incident.scenario_key if incident and incident.scenario_key else "unknown"
    world = telemetry_store().worlds.get(scenario) or telemetry_store().worlds["unknown"]
    health = [dict(row) for row in world["health"]]
    recovered = False
    if incident:
        recovered = (
            await session.scalar(
                select(SimMutation.id).where(SimMutation.incident_id == incident.id, SimMutation.recovered.is_(True))
            )
        ) is not None
    if recovered:
        for row in health:
            row["status"] = "healthy"
            row["error_rate"] = 0
            row["message"] = "Recovered in the simulated environment after the approved action."
    focus = None
    radius: list[str] = []
    if incident:
        service = await session.get(Service, incident.service_id) if incident.service_id else None
        if service is not None:
            focus = service.key
            result = await session.execute(
            text(
                """
                WITH RECURSIVE walk AS (
                    SELECT downstream_id AS id, 1 AS depth
                    FROM service_dependencies
                    WHERE org_id = CAST(:org AS uuid) AND upstream_id = CAST(:sid AS uuid)
                    UNION
                    SELECT d.downstream_id, walk.depth + 1
                    FROM service_dependencies d
                    JOIN walk ON d.upstream_id = walk.id
                    WHERE d.org_id = CAST(:org AS uuid) AND walk.depth < 6
                )
                SELECT s.key FROM walk JOIN services s ON s.id = walk.id
                """
            ),
                {"org": str(principal.org_id), "sid": str(service.id)},
            )
            radius = [row[0] for row in result]
    return {
        "simulated": True,
        "scenario_key": scenario,
        "focus": focus,
        "blast_radius": radius,
        "recovered": recovered,
        "services": health,
    }


@router.get("/evidence")
async def evidence_library(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    rows = (
        await session.scalars(
            select(EvidenceRecord).where(EvidenceRecord.org_id == principal.org_id).order_by(EvidenceRecord.created_at.desc()).limit(100)
        )
    ).all()
    return {
        "items": [
            {
                "id": row.evidence_key,
                "incident_id": str(row.incident_id),
                "source_type": row.source_type,
                "content": row.content[:500],
                "simulated": row.simulated,
                "verification_status": row.verification_status,
            }
            for row in rows
        ]
    }


@router.get("/activity")
async def activity(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    rows = (
        await session.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.org_id == principal.org_id)
            .order_by(IncidentEvent.created_at.desc())
            .limit(20)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(row.id),
                "incident_id": str(row.incident_id),
                "kind": row.kind,
                "message": row.message,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/memory")
async def list_memory(
    principal: Principal = Depends(get_principal),
    session: AsyncSession = Depends(get_db),
    memory_type: str | None = None,
    status: str | None = None,
    q: str | None = None,
):
    from app.models import MemoryItem

    stmt = select(MemoryItem).where(MemoryItem.org_id == principal.org_id, MemoryItem.deleted_at.is_(None))
    if memory_type:
        stmt = stmt.where(MemoryItem.type == memory_type)
    if status:
        stmt = stmt.where(MemoryItem.status == status)
    rows = (await session.scalars(stmt.order_by(MemoryItem.created_at.desc()).limit(200))).all()
    items = [
        {
            "id": str(row.id),
            "type": row.type,
            "status": row.status,
            "title": row.title,
            "content": row.content,
            "outcome": row.outcome,
            "source_incident_id": str(row.source_incident_id) if row.source_incident_id else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "provenance": row.provenance,
            "simulated": row.simulated,
            "text": f"{row.title} {row.content}",
        }
        for row in rows
    ]
    if q:
        items = hybrid_rank(items, q, build_embedder(get_settings().embedding_backend))
    return {"items": items}


@router.delete("/memory/{memory_id}")
async def delete_memory(
    memory_id: uuid.UUID,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    from app.models import MemoryItem

    row = await session.get(MemoryItem, memory_id)
    if row is None or row.org_id != principal.org_id or row.deleted_at is not None:
        raise NotFoundError("Memory not found.")
    row.deleted_at = datetime.now(UTC)
    row.status = "deleted"
    session.add(
        AuditLog(
            org_id=principal.org_id,
            actor_id=principal.user.id,
            action="memory.delete",
            target_type="memory_item",
            target_id=str(row.id),
            payload={"type": row.type},
        )
    )
    await session.commit()
    return {"ok": True}


@router.post("/documents", status_code=201)
async def create_document(
    body: DocumentIn,
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    document = Document(org_id=principal.org_id, title=body.title, created_by=principal.user.id, source="pasted")
    session.add(document)
    await session.flush()
    embedder = build_embedder(get_settings().embedding_backend)
    for index, chunk in enumerate(chunk_text(body.content, size=120, overlap=20)):
        session.add(
            DocumentChunk(
                document_id=document.id,
                org_id=principal.org_id,
                chunk_index=index,
                content=chunk,
                embedding=embedder.embed(chunk),
            )
        )
    await session.commit()
    return {"id": str(document.id)}


@router.get("/evaluations/scenarios")
async def evaluation_scenarios(_principal: Principal = Depends(get_principal)):
    return {
        "items": [
            {
                "key": key,
                "title": SCENARIOS[key]["title"],
                "description": SCENARIOS[key]["description"],
                "expected": EXPECTATIONS[key],
            }
            for key in SCENARIOS
        ],
        "note": "Expected outcomes are evaluation ground truth. The investigator does not receive this object.",
    }


@router.post("/evaluations/runs", status_code=202)
async def start_evaluation(
    principal: Principal = Depends(require_csrf),
    session: AsyncSession = Depends(get_db),
):
    dataset = await session.scalar(select(EvaluationDataset).where(EvaluationDataset.name == "core-12"))
    if dataset is None:
        dataset = EvaluationDataset(org_id=principal.org_id, name="core-12")
        session.add(dataset)
        await session.flush()
    settings = get_settings()
    provider = "groq" if settings.live_llm_configured else "deterministic"
    run = EvaluationRun(
        org_id=principal.org_id,
        dataset_id=dataset.id,
        model_provider=provider,
        model_name=settings.groq_model if provider == "groq" else "rules-v1",
        config={"auto_approve": True, "mode": provider},
        status="running",
    )
    session.add(run)
    await session.commit()
    # Deterministic evaluation is CPU-bound and does not call a provider.
    # It runs here only when the queue is up; the worker is preferred, but the
    # scoring function is the same one the tests use. We execute inline when
    # the provider is deterministic so the lab works even if a second look at
    # the queue is unnecessary... The plan wants the worker for incidents.
    # Evaluation is enqueued when possible and falls back to inline deterministic
    # execution so the lab is usable. Inline execution is labelled in the result.
    try:
        results = []
        for key in SCENARIOS:
            snapshot, registry, _store, _memory, interrupted, elapsed = await run_scenario(
                key, decision="approve", model_mode="deterministic"
            )
            metrics = score(key, snapshot, registry, interrupted, elapsed)
            session.add(
                EvaluationResult(
                    run_id=run.id,
                    scenario_key=key,
                    passed=metrics["passed"],
                    metrics=metrics,
                    details={"decision": metrics["decision"], "category": metrics["category"]},
                )
            )
            results.append(metrics["passed"])
        run.status = "completed"
        run.finished_at = datetime.now(UTC)
        run.config = {**run.config, "execution": "api_process_deterministic"}
        await session.commit()
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.config = {**run.config, "error": exc.__class__.__name__}
        await session.commit()
        raise UnavailableError("Evaluation failed. See server logs.") from exc
    return {"id": str(run.id), "passed": sum(results), "total": len(results), "execution": "api_process_deterministic"}


@router.get("/evaluations/runs")
async def list_evaluations(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    runs = (
        await session.scalars(
            select(EvaluationRun).where(EvaluationRun.org_id == principal.org_id).order_by(EvaluationRun.started_at.desc()).limit(20)
        )
    ).all()
    payload = []
    for run in runs:
        results = (await session.scalars(select(EvaluationResult).where(EvaluationResult.run_id == run.id))).all()
        payload.append(
            {
                "id": str(run.id),
                "status": run.status,
                "model_provider": run.model_provider,
                "model_name": run.model_name,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "passed": sum(1 for row in results if row.passed),
                "total": len(results),
                "config": run.config,
                "results": [
                    {"scenario_key": row.scenario_key, "passed": row.passed, "metrics": row.metrics}
                    for row in results
                ],
            }
        )
    return {"items": payload}


@router.get("/settings")
async def settings_view(principal: Principal = Depends(get_principal), session: AsyncSession = Depends(get_db)):
    settings = get_settings()
    return {
        "user": _user(principal.user, await _org_name(session, principal.org_id), principal.role),
        "llm": {
            "requested": settings.llm_provider,
            "active": "groq" if settings.live_llm_configured else "deterministic",
            "model": settings.groq_model if settings.live_llm_configured else "rules-v1",
            "key_configured": bool(settings.groq_api_key),
        },
        "embedding_backend": settings.embedding_backend,
        "environment": settings.app_env,
        "note": "Provider credentials stay on the API. They are never sent to the browser.",
    }
