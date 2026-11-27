"""Typed graph state and the initial snapshot for a run."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _append(left: list[Any] | None, right: list[Any] | None) -> list[Any]:
    return [*(left or []), *(right or [])]


def _or_flag(left: bool | None, right: bool | None) -> bool:
    return bool(left) or bool(right)


class IncidentState(TypedDict):
    incident_id: str
    run_id: str
    title: str
    description: str
    service_name: str
    severity: str
    detected_at: str
    model_mode: str
    mode: str
    plan: list[str]
    follow_up_answer: str
    investigation_round: int
    max_rounds: int
    max_steps: int
    steps: Annotated[int, operator.add]
    findings: Annotated[list[dict[str, Any]], _append]
    evidence: Annotated[list[dict[str, Any]], _append]
    tool_calls: Annotated[list[dict[str, Any]], _append]
    tasks: Annotated[list[dict[str, Any]], _append]
    events: Annotated[list[dict[str, Any]], _append]
    errors: Annotated[list[str], _append]
    hypotheses: list[dict[str, Any]]
    verification: dict[str, Any]
    remediation_plan: dict[str, Any]
    approval: dict[str, Any]
    execution_result: dict[str, Any]
    recovery: dict[str, Any]
    report: dict[str, Any]
    memory_plan: list[dict[str, Any]]
    status: str
    injection_detected: Annotated[bool, _or_flag]
    usage: dict[str, Any]
    halt: bool
    understanding: dict[str, Any]
    timeline: list[dict[str, Any]]
    evidence_requests: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    recommendations: list[dict[str, Any]]
    analysis: dict[str, Any]
    critical_failure: bool


def initial_state(
    *,
    incident_id: str,
    run_id: str,
    title: str,
    description: str,
    service_name: str,
    severity: str,
    detected_at: str,
    model_mode: str = "deterministic",
    mode: str = "sandbox",
    evidence: list[dict] | None = None,
    max_rounds: int = 2,
    max_steps: int = 24,
) -> IncidentState:
    return {
        "incident_id": incident_id,
        "run_id": run_id,
        "title": title,
        "description": description,
        "service_name": service_name,
        "severity": severity,
        "detected_at": detected_at,
        "model_mode": model_mode,
        "mode": mode,
        "plan": [],
        "follow_up_answer": "",
        "investigation_round": 0,
        "max_rounds": max_rounds,
        "max_steps": max_steps,
        "steps": 0,
        "findings": [],
        "evidence": list(evidence or []),
        "tool_calls": [],
        "tasks": [],
        "events": [],
        "errors": [],
        "hypotheses": [],
        "verification": {},
        "remediation_plan": {},
        "approval": {},
        "execution_result": {},
        "recovery": {},
        "report": {},
        "memory_plan": [],
        "status": "investigating",
        "injection_detected": False,
        "usage": {"input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0},
        "halt": False,
        "understanding": {},
        "timeline": [],
        "evidence_requests": [],
        "conflicts": [],
        "recommendations": [],
        "analysis": {},
        "critical_failure": False,
    }
