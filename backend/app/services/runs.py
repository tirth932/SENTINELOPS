"""Durable investigation runs. The API enqueues. The worker executes."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from langgraph.types import Command
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph import build_graph
from app.agents.state import initial_state
from app.config import get_settings
from app.logging import incident_id_var, log, org_id_var, run_id_var
from app.models import (
    AgentRun,
    AgentTask,
    AgentToolCall,
    ApprovalRequest,
    AuditLog,
    EvidenceRecord,
    Incident,
    IncidentEvent,
    MemoryItem,
    RemediationPlan,
    RootCauseHypothesis,
    Service,
    SimMutation,
)
from app.retrieval.embeddings import build_embedder
from app.simulator.store import InMemoryTelemetryStore
from app.tools.registry import ToolRegistry

_graph = None
_checkpointer_cm = None
_store = InMemoryTelemetryStore()


def _schedule_mutation(incident_id: str, item: dict) -> None:
    """Write one simulated action before the graph finishes, so another process can reconstruct it."""

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    async def write() -> None:
        from app.db import SessionLocal

        async with SessionLocal() as session:
            session.add(
                SimMutation(
                    incident_id=uuid.UUID(incident_id),
                    idempotency_key=item.get("idempotency_key") or "",
                    tool_name=item.get("tool") or "",
                    arguments=item.get("arguments") or {},
                    result=item.get("result") or {},
                    recovered=bool(item.get("recovered")),
                )
            )
            await session.commit()

    loop.create_task(write())


_store.on_mutation = _schedule_mutation
_emit_lock = asyncio.Lock()


def telemetry_store() -> InMemoryTelemetryStore:
    return _store


async def open_checkpointer():
    global _graph, _checkpointer_cm
    if _graph is not None:
        return _graph
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    settings = get_settings()
    # One autocommit session, with pipelines. Neon's transaction pooler does not keep that session.
    _checkpointer_cm = AsyncPostgresSaver.from_conn_string(settings.checkpointer_url)
    saver = await _checkpointer_cm.__aenter__()
    await saver.setup()
    from app.services.checkpoints import FencedSaver

    _graph = build_graph(FencedSaver(saver))
    return _graph


async def close_checkpointer() -> None:
    global _graph, _checkpointer_cm
    if _checkpointer_cm is not None:
        await _checkpointer_cm.__aexit__(None, None, None)
    _graph = None
    _checkpointer_cm = None


def _paused(snapshot) -> bool:
    if getattr(snapshot, "interrupts", None):
        return True
    for task in getattr(snapshot, "tasks", ()) or ():
        if getattr(task, "interrupts", None):
            return True
    return False


def _interrupt_payload(snapshot) -> dict:
    interrupts = list(getattr(snapshot, "interrupts", None) or [])
    if not interrupts:
        for task in getattr(snapshot, "tasks", ()) or ():
            interrupts.extend(getattr(task, "interrupts", None) or [])
    if not interrupts:
        return {}
    value = getattr(interrupts[0], "value", None)
    return value if isinstance(value, dict) else {"value": value}


async def _next_seq(session: AsyncSession, incident_id: uuid.UUID) -> int:
    current = await session.scalar(
        select(func.max(IncidentEvent.seq)).where(IncidentEvent.incident_id == incident_id)
    )
    return int(current or 0) + 1


async def append_event(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    incident_id: uuid.UUID,
    run_id: uuid.UUID | None,
    kind: str,
    message: str,
    payload: dict | None = None,
    redis=None,
) -> None:
    await session.scalar(select(Incident.id).where(Incident.id == incident_id).with_for_update())
    event = IncidentEvent(
        seq=await _next_seq(session, incident_id),
        org_id=org_id,
        incident_id=incident_id,
        run_id=run_id,
        kind=kind,
        message=message,
        payload=payload or {},
    )
    session.add(event)
    await session.commit()
    if redis is not None:
        body = json.dumps(
            {
                "id": str(event.id),
                "seq": event.seq,
                "kind": kind,
                "message": message,
                "payload": payload or {},
                "run_id": str(run_id) if run_id else None,
            }
        )
        try:
            await redis.publish(f"incident:{incident_id}", body)
        except Exception as exc:  # noqa: BLE001
            log.warning("redis_publish_failed", error=str(exc))


def _parse_dt(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


async def _replace_children(session: AsyncSession, run: AgentRun, incident: Incident, values: dict) -> None:
    await session.execute(delete(EvidenceRecord).where(EvidenceRecord.run_id == run.id))
    await session.execute(delete(RootCauseHypothesis).where(RootCauseHypothesis.run_id == run.id))
    await session.execute(delete(AgentToolCall).where(AgentToolCall.run_id == run.id))
    await session.execute(delete(AgentTask).where(AgentTask.run_id == run.id))
    for item in dedupe_evidence(values.get("evidence") or []):
        session.add(
            EvidenceRecord(
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                evidence_key=item["id"],
                source_type=item["source_type"],
                source_ref=str(item.get("source_ref") or ""),
                observed_at=_parse_dt(item.get("timestamp")),
                content=item.get("content") or "",
                service_key=item.get("service") or "",
                verification_status=item.get("verification_status") or "observed",
                simulated=bool(item.get("simulated", True)),
                attributes=item.get("attributes") or {},
            )
        )
    for item in values.get("hypotheses") or []:
        session.add(
            RootCauseHypothesis(
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                category=item.get("category") or "",
                description=item.get("description") or "",
                status=(values.get("verification") or {}).get("decision") or item.get("status") or "candidate",
                supporting=item.get("supporting") or [],
                contradicting=item.get("contradicting") or [],
                missing=item.get("missing") or [],
                explanation=item.get("explanation") or "",
                confidence=item.get("confidence"),
                rank=item.get("rank"),
                details=item.get("details"),
            )
        )
    for call in values.get("tool_calls") or []:
        session.add(
            AgentToolCall(
                run_id=run.id,
                tool_name=call.get("tool") or "",
                arguments=call.get("arguments") or {},
                result=call.get("result") or {},
                status=call.get("status") or "",
                dry_run=bool(call.get("dry_run")),
                duration_ms=int(call.get("duration_ms") or 0),
                error=call.get("error") or "",
            )
        )
        session.add(
            AuditLog(
                org_id=incident.org_id,
                actor_id=None,
                action=f"tool.{call.get('tool')}",
                target_type="incident",
                target_id=str(incident.id),
                payload={"status": call.get("status"), "dry_run": call.get("dry_run"), "run_id": str(run.id)},
            )
        )
    for task in values.get("tasks") or []:
        session.add(
            AgentTask(
                run_id=run.id,
                agent=task.get("agent") or "",
                status=task.get("status") or "",
                summary=task.get("summary") or "",
                payload=task.get("payload") or {},
            )
        )
    plan = values.get("remediation_plan") or {}
    await session.execute(delete(RemediationPlan).where(RemediationPlan.run_id == run.id))
    if plan.get("tool") or plan.get("recommendations"):
        session.add(
            RemediationPlan(
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                summary=plan.get("summary") or "",
                risk=plan.get("risk") or "",
                impact=plan.get("impact") or "",
                rollback=plan.get("rollback") or "",
                payload=plan,
            )
        )
    report = values.get("report") or {}
    if report:
        incident.summary = report.get("summary") or incident.summary
    incident.status = values.get("status") or incident.status
    if incident.status == "resolved":
        incident.resolved_at = datetime.now(UTC)
    attempts = list((run.usage or {}).get("attempts") or [])
    run.usage = dict(values.get("usage") or {})
    if attempts:
        run.usage["attempts"] = attempts
    run.report = report or {}
    run.model_provider = (report.get("model_mode") if report else None) or run.model_provider
    await _save_memory(session, incident, run, values.get("memory_plan") or [])
    await _save_mutations(session, incident.id)


async def _save_memory(session: AsyncSession, incident: Incident, run: AgentRun, drafts: list[dict]) -> None:
    embedder = build_embedder(get_settings().embedding_backend)
    for draft in drafts:
        if draft.get("type") == "procedural":
            continue
        exists = await session.scalar(
            select(MemoryItem.id).where(
                MemoryItem.org_id == incident.org_id,
                MemoryItem.content_hash == draft["content_hash"],
                MemoryItem.deleted_at.is_(None),
            )
        )
        if exists:
            continue
        session.add(
            MemoryItem(
                org_id=incident.org_id,
                type=draft["type"],
                status=draft["status"],
                title=draft["title"],
                content=draft["content"],
                content_hash=draft["content_hash"],
                source_incident_id=incident.id,
                source_run_id=run.id,
                created_by=draft.get("created_by") or "policy_gate",
                provenance=draft.get("provenance") or {},
                embedding=embedder.embed(draft["content"]),
                simulated=True,
                outcome=draft.get("outcome") or "",
                expires_at=_parse_dt(draft.get("expires_at")),
            )
        )


async def _hydrate_simulator(session: AsyncSession, incident_id: uuid.UUID) -> None:
    """Rebuild simulated actions from Postgres. The catalog worlds themselves are deterministic."""

    rows = list(
        (
            await session.scalars(
                select(SimMutation).where(SimMutation.incident_id == incident_id).order_by(SimMutation.created_at)
            )
        ).all()
    )
    items: list[dict] = []
    for row in rows:
        item = {
            "tool": row.tool_name,
            "arguments": row.arguments or {},
            "result": row.result or {},
            "recovered": row.recovered,
            "idempotency_key": row.idempotency_key or "",
        }
        items.append(item)
        if row.idempotency_key:
            _store.idempotency[row.idempotency_key] = dict(row.result or {})
    _store.mutations[str(incident_id)] = items


async def _save_mutations(session: AsyncSession, incident_id: uuid.UUID) -> None:
    await session.execute(delete(SimMutation).where(SimMutation.incident_id == incident_id))
    for item in _store.mutations.get(str(incident_id), []):
        session.add(
            SimMutation(
                incident_id=incident_id,
                idempotency_key=item.get("idempotency_key") or "",
                tool_name=item.get("tool") or "",
                arguments=item.get("arguments") or {},
                result=item.get("result") or {},
                recovered=bool(item.get("recovered")),
            )
        )


async def _load(session: AsyncSession, run_id: str) -> tuple[AgentRun, Incident, Service | None]:
    run = await session.get(AgentRun, uuid.UUID(run_id))
    if run is None:
        raise RuntimeError(f"run {run_id} not found")
    incident = await session.get(Incident, run.incident_id)
    if incident is None:
        raise RuntimeError("incident is incomplete")
    service = await session.get(Service, incident.service_id) if incident.service_id else None
    return run, incident, service


async def _emit_factory(org_id, incident_id, run_id, redis):
    async def emit(event: dict) -> None:
        async with _emit_lock:
            from app.db import SessionLocal

            async with SessionLocal() as session:
                await append_event(
                    session,
                    org_id=org_id,
                    incident_id=incident_id,
                    run_id=run_id,
                    kind=event.get("kind") or "update",
                    message=event.get("message") or "",
                    payload={"agent": event.get("agent"), **(event.get("payload") or {})},
                    redis=redis,
                )

    return emit


_ACTIVE_STATUSES = {"queued", "running", "investigating"}
_TERMINAL_RUNS = {"completed", "cancelled", "failed", "partially_completed", "awaiting_input", "awaiting_approval"}
BLOCKING_RUN_STATUSES = frozenset({"queued", "running", "awaiting_input", "awaiting_approval"})


def should_start_run(status: str) -> bool:
    return status == "queued"


def investigation_is_open(status: str) -> bool:
    """True while this run still owns the incident. A finished outcome does not."""

    return status in BLOCKING_RUN_STATUSES


def investigation_model_mode(*, mode: str, configured_provider: str, live: bool) -> str:
    """A missing Groq key stays unconfigured. Deterministic mode asks the operator."""

    if mode == "real" and configured_provider == "groq" and not live:
        return "unconfigured"
    if live:
        return "groq"
    return "deterministic"


def dedupe_evidence(items: list[dict]) -> list[dict]:
    """Keep the last copy of each evidence id. Rows without an id are not stored."""

    found: dict[str, dict] = {}
    for item in items:
        item_id = item.get("id")
        if not item_id:
            continue
        found[str(item_id)] = item
    return list(found.values())


def classify_finished_run(values: dict, incident_status: str) -> tuple[str, str]:
    """Return (run_status, incident_status). A failed specialist is not a successful completion."""
    tasks = values.get("tasks") or []
    specialist_failed = any(isinstance(task, dict) and task.get("status") == "failed" for task in tasks)
    if values.get("critical_failure"):
        return "failed", "failed"
    if specialist_failed:
        if incident_status in {"resolved", "completed"}:
            return "partially_completed", "partially_completed"
        return "partially_completed", incident_status
    if incident_status in {"resolved", "escalated", "failed"}:
        return "completed", incident_status
    return incident_status, incident_status


def settle_interrupted(run: Any, incident: Any | None, prior_runs: list[Any]) -> None:
    """Mark a run cancelled. Keep an older report's incident status when one exists."""
    run.status = "cancelled"
    run.error = "worker_interrupted"
    run.finished_at = datetime.now(UTC)
    if incident is None:
        return
    if not restore_prior_on(incident, prior_runs, run.id):
        if incident.status in _ACTIVE_STATUSES:
            incident.status = "cancelled"


def restore_prior_on(incident: Any, prior_runs: list[Any], current_id: Any) -> bool:
    for prior in prior_runs:
        if prior.id == current_id or not prior.report:
            continue
        if prior.status in _ACTIVE_STATUSES:
            continue
        incident.status = prior.status
        summary = prior.report.get("summary") if isinstance(prior.report, dict) else ""
        if summary:
            incident.summary = summary
        return True
    return False


async def restore_prior_incident(session: AsyncSession, incident: Incident, current_run_id: uuid.UUID) -> bool:
    priors = list(
        (
            await session.scalars(
                select(AgentRun)
                .where(AgentRun.incident_id == incident.id, AgentRun.id != current_run_id)
                .order_by(AgentRun.created_at.desc())
            )
        ).all()
    )
    return restore_prior_on(incident, priors, current_run_id)


async def cancel_persisted_run(run_id: str, redis=None) -> None:
    from app.db import SessionLocal

    async with SessionLocal() as session:
        try:
            run_uuid = uuid.UUID(run_id)
        except ValueError:
            return
        run = await session.get(AgentRun, run_uuid)
        if run is None or run.status in _TERMINAL_RUNS:
            return
        incident = await session.get(Incident, run.incident_id)
        priors = list(
            (
                await session.scalars(
                    select(AgentRun)
                    .where(AgentRun.incident_id == run.incident_id, AgentRun.id != run.id)
                    .order_by(AgentRun.created_at.desc())
                )
            ).all()
        )
        settle_interrupted(run, incident, priors)
        await session.commit()
        if incident is not None:
            await append_event(
                session,
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                kind="cancelled",
                message="The worker stopped before the run finished.",
                payload={"status": "cancelled"},
                redis=redis,
            )


async def sweep_stuck_runs(pool=None) -> int:
    """Recover or cancel runs left behind by a stopped worker."""

    result = await recover_stuck_runs(pool)
    return int(result["cancelled"])


def _failure_message(exc: Exception) -> str:
    text = str(exc).lower()
    if "model" in text and ("not exist" in text or "model_not_found" in text or "do not have access" in text):
        return "Groq rejected the configured model. Change GROQ_MODEL to one this key can use, then investigate again."
    return f"Investigation failed: {exc.__class__.__name__}"


async def _fence(session: AsyncSession, run_id: uuid.UUID, claim_token: uuid.UUID | None) -> bool:
    """Commit only while this claim still owns the row. No token keeps the existing worker path."""

    if claim_token is None:
        return True
    from app.services.execution import require_claim

    if await require_claim(session, run_id, claim_token):
        return True
    await session.rollback()
    return False


async def execute_run(run_id: str, redis=None, claim_token: uuid.UUID | None = None) -> None:
    try:
        if claim_token is None:
            await _execute_run(run_id, redis)
        else:
            await _execute_run(run_id, redis, claim_token=claim_token)
    except asyncio.CancelledError:
        if claim_token is None:
            await note_interruption(run_id, redis)
        else:
            await note_interruption(run_id, redis, claim_token=claim_token)
        raise


async def _execute_run(run_id: str, redis=None, claim_token: uuid.UUID | None = None) -> None:
    from app.db import SessionLocal

    graph = await open_checkpointer()
    async with SessionLocal() as session:
        run, incident, service = await _load(session, run_id)
        usage = dict(run.usage or {})
        owned = claim_token is not None and run.claim_token == claim_token and run.status == "running"
        resuming = run.status == "running" and (usage.get("recovery") or {}).get("action") == "resume"
        if not owned and not resuming and not should_start_run(run.status):
            return
        if not owned and not resuming:
            run.status = "running"
            run.started_at = datetime.now(UTC)
            incident.status = "investigating"
            await session.commit()
        org_id, incident_id = incident.org_id, incident.id
        mode = incident.mode or ("sandbox" if incident.scenario_key else "real")
        scenario = incident.scenario_key or ""
        detected = incident.detected_at.isoformat()
        title, description, severity = incident.title, incident.description, incident.severity
        service_name = service.key if service else ""
        from app.models import EvidenceRecord, MemoryItem

        memory_rows = (
            await session.scalars(
                select(MemoryItem)
                .where(MemoryItem.org_id == incident.org_id, MemoryItem.deleted_at.is_(None))
                .limit(20)
            )
        ).all()
        memory_items = [
            {"id": str(row.id), "title": row.title, "content": (row.content or "")[:500]}
            for row in memory_rows
        ]
        stored = (
            await session.scalars(select(EvidenceRecord).where(EvidenceRecord.incident_id == incident.id))
        ).all()
        if mode == "sandbox":
            await _hydrate_simulator(session, incident.id)
        prior_evidence = [
            {
                "id": row.evidence_key,
                "source_type": row.source_type,
                "source_ref": row.source_ref,
                "content": row.content,
                "service": row.service_key,
                "verification_status": row.verification_status,
                "simulated": row.simulated,
                "timestamp": row.observed_at.isoformat() if row.observed_at else "",
                "attributes": row.attributes or {},
            }
            for row in stored
        ]
    incident_id_var.set(str(incident_id))
    run_id_var.set(run_id)
    org_id_var.set(str(org_id))
    hold = float(os.environ.get("SENTINELOPS_WORKER_HOLD_SECONDS") or 0)
    if hold > 0 and not resuming:
        await asyncio.sleep(hold)
    if mode == "sandbox":
        _store.bind(str(incident_id), scenario or "unknown")
    registry = ToolRegistry(_store, budget=get_settings().agent_tool_budget)
    # The worker default budget is 8 inside the registry; settings may be lower.
    registry.budget = max(get_settings().agent_tool_budget, 8)
    emit = await _emit_factory(org_id, incident_id, uuid.UUID(run_id), redis)
    await emit({"kind": "received", "agent": "system", "message": "Incident received.", "payload": {}})
    settings = get_settings()
    state = initial_state(
        incident_id=str(incident_id),
        run_id=run_id,
        title=title,
        description=description,
        service_name=service_name,
        severity=severity,
        detected_at=detected,
        model_mode=investigation_model_mode(
            mode=mode,
            configured_provider=settings.llm_provider,
            live=settings.live_llm_configured,
        ),
        mode=mode,
        evidence=prior_evidence,
        max_rounds=get_settings().max_investigation_rounds,
        max_steps=get_settings().max_graph_steps,
    )
    config = {
        "configurable": {
            "thread_id": run_id,
            "resuming": resuming,
            "registry": registry,
            "store": _store,
            "emit": emit,
            "memory_items": memory_items,
        },
        "recursion_limit": 50,
    }
    from app.services.checkpoints import claim_scope

    fence_token = claim_scope.set((uuid.UUID(run_id), claim_token)) if claim_token is not None else None
    try:
        if claim_token is not None:
            from app.services.resume import invocation_for

            preview = await graph.aget_state(config)
            argument = await invocation_for(run_id, preview, state)
            await graph.ainvoke(argument, config)
        elif resuming:
            await graph.ainvoke(None, config)
        else:
            await graph.ainvoke(state, config)
        snapshot = await graph.aget_state(config)
        await _finish(run_id, snapshot, redis, claim_token=claim_token)
    except Exception as exc:
        log.error("run_failed", error_category="investigation", error_type=exc.__class__.__name__)
        async with SessionLocal() as session:
            run, incident, _service = await _load(session, run_id)
            if run.status == "completed":
                return
            run.status = "failed"
            named = exc.__class__.__name__ in {"ResumeMismatch", "CheckpointOwnershipError"}
            run.error = str(exc)[:500] if named else exc.__class__.__name__
            run.finished_at = datetime.now(UTC)
            if not await restore_prior_incident(session, incident, run.id):
                incident.status = "failed"
            if not await _fence(session, run.id, claim_token):
                return
            await session.commit()
            from app.metrics import record_investigation

            record_investigation("failed")
            await append_event(
                session,
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                kind="failed",
                message=_failure_message(exc),
                payload={},
                redis=redis,
            )
    finally:
        if fence_token is not None:
            claim_scope.reset(fence_token)


async def resume_run(run_id: str, decision: dict, redis=None) -> None:
    from app.db import SessionLocal

    graph = await open_checkpointer()
    async with SessionLocal() as session:
        run, incident, _service = await _load(session, run_id)
        org_id, incident_id = incident.org_id, incident.id
        if (incident.mode or "sandbox") == "sandbox":
            _store.bind(str(incident_id), incident.scenario_key or "unknown")
    registry = ToolRegistry(_store, budget=8)
    emit = await _emit_factory(org_id, incident_id, uuid.UUID(run_id), redis)
    config = {
        "configurable": {"thread_id": run_id, "registry": registry, "store": _store, "emit": emit},
        "recursion_limit": 50,
    }
    try:
        await graph.ainvoke(Command(resume=decision), config)
        snapshot = await graph.aget_state(config)
        await _finish(run_id, snapshot, redis)
    except asyncio.CancelledError:
        await note_interruption(run_id, redis)
        raise


async def _finish(run_id: str, snapshot, redis, claim_token: uuid.UUID | None = None) -> None:
    from app.db import SessionLocal

    values: dict[str, Any] = snapshot.values
    async with SessionLocal() as session:
        run, incident, _service = await _load(session, run_id)
        if run.report and run.status in _TERMINAL_RUNS:
            return
        await _replace_children(session, run, incident, values)
        if _paused(snapshot):
            payload = _interrupt_payload(snapshot)
            follow_up = payload.get("kind") == "follow_up"
            run.status = "awaiting_input" if follow_up else "awaiting_approval"
            incident.status = run.status
            if not follow_up:
                session.add(
                    ApprovalRequest(
                        org_id=incident.org_id,
                        incident_id=incident.id,
                        run_id=run.id,
                        status="pending",
                        payload=payload,
                    )
                )
            if not await _fence(session, run.id, claim_token):
                return
            run.claim_token = None
            run.lease_until = None
            await append_event(
                session,
                org_id=incident.org_id,
                incident_id=incident.id,
                run_id=run.id,
                kind="follow_up" if follow_up else "awaiting_approval",
                message="The investigation is waiting for more context." if follow_up else "Remediation is waiting for a human decision.",
                payload=payload,
                redis=redis,
            )
            return
        run_status, incident_status = classify_finished_run(values, incident.status)
        run.status = run_status
        incident.status = incident_status
        run.finished_at = datetime.now(UTC)
        if not await _fence(session, run.id, claim_token):
            return
        await session.commit()
        from app.metrics import record_investigation

        record_investigation(incident_status)
        kind = "completed" if run_status == "completed" else run_status
        await append_event(
            session,
            org_id=incident.org_id,
            incident_id=incident.id,
            run_id=run.id,
            kind=kind,
            message=f"Run finished with status {incident.status}.",
            payload={"status": run_status},
            redis=redis,
        )


def _attempt(usage: dict, action: str) -> dict:
    updated = dict(usage)
    attempts = list(updated.get("attempts") or [])
    attempts.append({"action": action, "at": datetime.now(UTC).isoformat()})
    updated["attempts"] = attempts
    return updated


async def note_interruption(run_id: str, redis=None, claim_token: uuid.UUID | None = None) -> None:
    """Remember that the worker stopped. The first interrupt can be resumed. The next one is cancelled."""

    from app.db import SessionLocal

    async with SessionLocal() as session:
        try:
            run_uuid = uuid.UUID(run_id)
        except ValueError:
            return
        run = await session.get(AgentRun, run_uuid)
        if run is None or run.status in _TERMINAL_RUNS:
            return
        usage = dict(run.usage or {})
        resume_count = sum(1 for item in usage.get("attempts") or [] if item.get("action") == "resume")
        if resume_count >= 1:
            incident = await session.get(Incident, run.incident_id)
            priors = list(
                (
                    await session.scalars(
                        select(AgentRun)
                        .where(AgentRun.incident_id == run.incident_id, AgentRun.id != run.id)
                        .order_by(AgentRun.created_at.desc())
                    )
                ).all()
            )
            settle_interrupted(run, incident, priors)
            run.usage = _attempt(usage, "cancel")
            if not await _fence(session, run.id, claim_token):
                return
            await session.commit()
            return
        updated = _attempt(usage, "interrupted")
        updated["interrupted"] = True
        run.usage = updated
        if not await _fence(session, run.id, claim_token):
            return
        await session.commit()
        if redis is not None:
            incident = await session.get(Incident, run.incident_id)
            if incident is not None:
                await append_event(
                    session,
                    org_id=incident.org_id,
                    incident_id=incident.id,
                    run_id=run.id,
                    kind="interrupted",
                    message="The worker stopped. The run can resume from its last checkpoint.",
                    payload={"status": run.status},
                    redis=redis,
                )


async def release_attachment(attachment_id: str) -> None:
    """Return an in-flight extraction to uploaded so another worker can retry it."""

    from app.db import SessionLocal
    from app.models import Attachment

    try:
        parsed = uuid.UUID(attachment_id)
    except ValueError:
        return
    async with SessionLocal() as session:
        row = await session.get(Attachment, parsed)
        if row is None or row.status != "processing":
            return
        row.status = "uploaded"
        await session.commit()


async def reconcile_attachments(pool) -> dict[str, int]:
    """Enqueue attachments Postgres still owes. A live extract keeps its advisory lock.

    `skip_locked` lets two workers run this at the same time. The job id stays
    `attachment:{id}`. This does not open the checkpointer and does not touch runs.
    """

    from app.db import SessionLocal
    from app.models import Attachment
    from app.services.recovery import advisory_key, attachment_needs_requeue

    counts = {"attachments": 0}
    if pool is None:
        return counts
    attachment_ids: list[str] = []
    async with SessionLocal() as session:
        claimed: set[uuid.UUID] = set()
        uploaded = list(
            (
                await session.scalars(
                    select(Attachment).where(Attachment.status == "uploaded").with_for_update(skip_locked=True)
                )
            ).all()
        )
        for attachment in uploaded:
            if not attachment_needs_requeue(status=attachment.status, worker_holds_lock=False):
                continue
            claimed.add(attachment.id)
            attachment_ids.append(str(attachment.id))
        processing = list(
            (
                await session.scalars(
                    select(Attachment).where(Attachment.status == "processing").with_for_update(skip_locked=True)
                )
            ).all()
        )
        if processing:
            from app.services.locks import DirectAdvisory

            probe = DirectAdvisory(get_settings().database_url)
            await probe.connect()
            try:
                for attachment in processing:
                    if attachment.id in claimed:
                        continue
                    key = advisory_key(attachment.id)
                    acquired = await probe.try_lock_bigint(key)
                    try:
                        if not attachment_needs_requeue(status=attachment.status, worker_holds_lock=not acquired):
                            continue
                        attachment.status = "uploaded"
                        attachment.claim_token = None
                        attachment.lease_until = None
                        attachment_ids.append(str(attachment.id))
                    finally:
                        if acquired:
                            await probe.unlock_bigint(key)
            finally:
                await probe.aclose()
        await session.commit()
    failed = await requeue_attachments(pool, attachment_ids)
    counts["attachments"] = len(attachment_ids) - len(failed)
    return counts


async def requeue_attachments(pool, attachment_ids: list[str]) -> list[str]:
    """Enqueue released attachments. A Redis failure is returned and logged, not discarded."""

    failed: list[str] = []
    for attachment_id in attachment_ids:
        try:
            await pool.enqueue_job(
                "process_attachment",
                attachment_id,
                "",
                _job_id=f"attachment:{attachment_id}",
            )
        except Exception as exc:  # noqa: BLE001 — the caller still has to finish shutdown
            log.error(
                "attachment_requeue_failed",
                error_category="worker",
                error_type=exc.__class__.__name__,
                attachment_id=attachment_id,
            )
            failed.append(attachment_id)
    return failed


async def _enqueue_existing(pool, name: str, identifier: str) -> None:
    if pool is None:
        return
    job_id = f"run:{identifier}" if name == "run_investigation" else f"attachment:{identifier}"
    try:
        job = await pool.enqueue_job(name, identifier, "", _job_id=job_id)
        if job is None and name == "run_investigation":
            # The interrupted job id is still in Redis after max_tries=1. Resume needs its own id.
            await pool.enqueue_job(name, identifier, "", _job_id=f"{job_id}:resume")
    except Exception as exc:  # noqa: BLE001 — recovery must not crash the worker
        log.warning("recovery_enqueue_failed", error_category="worker", error_type=exc.__class__.__name__)


async def recover_stuck_runs(pool=None) -> dict[str, int]:
    """Resume a checkpoint once, keep a finished report, or cancel work that cannot resume."""

    from app.db import SessionLocal
    from app.services.recovery import checkpoint_flags, decide_recovery

    counts = {"resumed": 0, "cancelled": 0, "kept": 0, "requeued": 0, "attachments": 0}
    graph = None
    try:
        graph = await open_checkpointer()
    except Exception as exc:  # noqa: BLE001
        log.warning("recovery_checkpoint_unavailable", error_category="worker", error_type=exc.__class__.__name__)
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.run_timeout_seconds)
    resume_ids: list[str] = []
    finish_later: list[tuple[str, object]] = []
    async with SessionLocal() as session:
        rows = list(
            (
                await session.scalars(
                    select(AgentRun).where(AgentRun.status.in_(("running", "queued"))).with_for_update(skip_locked=True)
                )
            ).all()
        )
        for run in rows:
            if run.status == "queued":
                resume_ids.append(str(run.id))
                counts["requeued"] += 1
                continue
            usage = dict(run.usage or {})
            resume_count = sum(1 for item in usage.get("attempts") or [] if item.get("action") == "resume")
            interrupted = bool(usage.get("interrupted"))
            stale = run.started_at is None or run.started_at < cutoff
            has_report = bool(run.report)
            pending = False
            finished = False
            snapshot = None
            if graph is not None and not has_report:
                try:
                    snapshot = await graph.aget_state({"configurable": {"thread_id": str(run.id)}})
                    pending, finished = checkpoint_flags(snapshot, readable=True)
                except Exception:  # noqa: BLE001
                    snapshot = None
                    pending, finished = checkpoint_flags(None, readable=False)
            action = decide_recovery(
                has_report=has_report,
                checkpoint_pending=pending,
                checkpoint_finished=finished,
                interrupted=interrupted,
                stale=stale,
                resume_count=resume_count,
            )
            if action == "leave":
                continue
            if action == "resume" and pool is None:
                continue
            if action == "keep_report":
                if not has_report and snapshot is not None and finished:
                    finish_later.append((str(run.id), snapshot))
                elif run.status == "running":
                    run.status = "completed"
                    run.finished_at = datetime.now(UTC)
                    run.usage = _attempt(usage, "keep_report")
                counts["kept"] += 1
                continue
            if action == "resume":
                updated = _attempt(usage, "resume")
                updated["interrupted"] = False
                updated["recovery"] = {"action": "resume"}
                run.usage = updated
                run.started_at = datetime.now(UTC)
                resume_ids.append(str(run.id))
                counts["resumed"] += 1
                from app.metrics import record_job

                record_job("recovered", 0)
                continue
            incident = await session.get(Incident, run.incident_id)
            priors = list(
                (
                    await session.scalars(
                        select(AgentRun)
                        .where(AgentRun.incident_id == run.incident_id, AgentRun.id != run.id)
                        .order_by(AgentRun.created_at.desc())
                    )
                ).all()
            )
            settle_interrupted(run, incident, priors)
            run.usage = _attempt(dict(run.usage or {}), "cancel")
            counts["cancelled"] += 1
            from app.metrics import record_job

            record_job("cancelled", 0)
        await session.commit()
    for run_id, snapshot in finish_later:
        await _finish(run_id, snapshot, None)
    for run_id in resume_ids:
        await _enqueue_existing(pool, "run_investigation", run_id)
    attachment_counts = await reconcile_attachments(pool)
    counts["attachments"] = attachment_counts["attachments"]
    if any(counts.values()):
        log.warning("runs_recovered", error_category="worker", **{key: value for key, value in counts.items()})
    return counts
