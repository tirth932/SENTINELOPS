"""Decides which memories may be written. Unverified guesses never become semantic knowledge."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from app.agents.report import scrub


def _hash(memory_type: str, title: str, content: str) -> str:
    raw = f"{memory_type}|{title}|{content}".encode()
    return hashlib.sha256(raw).hexdigest()


def _draft(
    *,
    memory_type: str,
    status: str,
    title: str,
    content: str,
    outcome: str,
    source_incident_id: str,
    source_run_id: str,
    expires_in_days: int | None,
) -> dict[str, Any]:
    clean = scrub(content)
    item = {
        "type": memory_type,
        "status": status,
        "title": scrub(title)[:240],
        "content": clean,
        "outcome": outcome,
        "content_hash": _hash(memory_type, title, clean),
        "source_incident_id": source_incident_id,
        "source_run_id": source_run_id,
        "created_by": "policy_gate",
        "provenance": {
            "policy": "memory_gate_v1",
            "outcome": outcome,
            "status": status,
        },
        "expires_at": (
            (datetime.now(UTC) + timedelta(days=expires_in_days)).isoformat() if expires_in_days else None
        ),
    }
    return item


def plan_memory_writes(state: dict[str, Any]) -> list[dict[str, Any]]:
    verification = state.get("verification") or {}
    decision = verification.get("decision")
    recovery = state.get("recovery") or {}
    approval = state.get("approval") or {}
    incident_id = state.get("incident_id", "")
    run_id = state.get("run_id", "")
    service = state.get("service_name", "")
    category = verification.get("category")
    statement = ((state.get("report") or {}).get("root_cause") or {}).get("statement", "")
    drafts: list[dict[str, Any]] = []

    if decision == "supported" and recovery.get("checked"):
        outcome = "success" if recovery.get("recovered") else "failed"
        drafts.append(
            _draft(
                memory_type="episodic",
                status="verified",
                title=f"{service}: {category or 'investigation'}",
                content=(
                    f"Service {service}. Category {category}. Outcome {outcome}. "
                    f"{statement} Telemetry was simulated. The recovery check was independent."
                ),
                outcome=outcome,
                source_incident_id=incident_id,
                source_run_id=run_id,
                expires_in_days=None,
            )
        )
        if outcome == "success" and category:
            drafts.append(
                _draft(
                    memory_type="semantic",
                    status="verified",
                    title=f"Verified pattern: {category} on {service}",
                    content=(
                        f"A verified investigation linked {category} on {service} to the cited evidence "
                        f"and a successful simulated recovery. This is not a calibrated probability."
                    ),
                    outcome="success",
                    source_incident_id=incident_id,
                    source_run_id=run_id,
                    expires_in_days=90,
                )
            )
        return drafts

    if decision in {"insufficient", "rejected", "multiple"} or approval.get("decision") in {
        "reject",
        "request_changes",
    }:
        drafts.append(
            _draft(
                memory_type="episodic",
                status="candidate",
                title=f"{service}: investigation unresolved",
                content=(
                    f"Investigation of {service} ended with decision {decision or approval.get('decision')}. "
                    f"{statement} This record is not verified knowledge."
                ),
                outcome="unresolved",
                source_incident_id=incident_id,
                source_run_id=run_id,
                expires_in_days=None,
            )
        )
    return drafts
