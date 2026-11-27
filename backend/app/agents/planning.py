"""Supervisor routing. Decisions are explicit and testable."""

from __future__ import annotations

ANALYSTS = (
    "log_analyst",
    "metrics_analyst",
    "trace_analyst",
    "deployment_investigator",
)


REAL_SPECIALISTS = (
    "log_analyst",
    "metrics_analyst",
    "trace_analyst",
    "deployment_investigator",
    "vision_analyst",
    "document_analyst",
    "infrastructure_analyst",
    "database_analyst",
    "knowledge_analyst",
    "security_analyst",
)


def plan_from_evidence(evidence: list[dict]) -> list[str]:
    """Choose specialists from the kind of evidence, not from a symptom table."""

    kinds = {str(item.get("source_type") or "") for item in evidence}
    plan: list[str] = []
    if "image" in kinds:
        plan.append("vision_analyst")
    if kinds & {"log", "document", "report"}:
        plan.append("document_analyst")
    if "log" in kinds:
        plan.append("log_analyst")
    if "metric" in kinds:
        plan.append("metrics_analyst")
    if "trace" in kinds:
        plan.append("trace_analyst")
    if "deployment" in kinds:
        plan.append("deployment_investigator")
    if not plan:
        plan.append("knowledge_analyst")
    return plan


_KIND_FOR_SPECIALIST = {
    "log_analyst": frozenset({"log"}),
    "metrics_analyst": frozenset({"metric"}),
    "trace_analyst": frozenset({"trace"}),
    "deployment_investigator": frozenset({"deployment"}),
    "vision_analyst": frozenset({"image"}),
    "document_analyst": frozenset({"document", "log", "report"}),
    "infrastructure_analyst": frozenset({"document"}),
    "database_analyst": frozenset({"document"}),
    "knowledge_analyst": frozenset(),
}


def specialists_for(plan: list[str], evidence: list[dict]) -> list[str]:
    """Drop specialists that would have nothing to read. A written account is a report."""

    kinds = {str(item.get("source_type") or "") for item in evidence}
    chosen: list[str] = []
    for name in plan:
        needed = _KIND_FOR_SPECIALIST.get(name)
        if needed is None:
            continue
        if not needed or kinds & needed:
            chosen.append(name)
    if kinds & {"report", "document", "log"} and "document_analyst" not in chosen:
        chosen.insert(0, "document_analyst")
    if not chosen:
        return plan_from_evidence(evidence)
    return list(dict.fromkeys(chosen))


def choose_plan(title: str, description: str) -> list[str]:
    """Pick specialist agents from the incident text. An HTTP 5xx gets the full set."""

    text = f"{title} {description}".lower()
    if any(token in text for token in ("500", "error", "errors", "failing", "failed", "exception")):
        return list(ANALYSTS)
    plan: list[str] = []
    if any(token in text for token in ("cpu", "memory", "latency", "slow", "utilization")):
        plan.extend(["metrics_analyst", "log_analyst"])
    if any(token in text for token in ("trace", "traces", "timeout", "upstream")):
        plan.extend(["trace_analyst", "log_analyst"])
    if any(token in text for token in ("deploy", "deployment", "release")):
        plan.extend(["deployment_investigator", "log_analyst"])
    if not plan:
        return list(ANALYSTS)
    return list(dict.fromkeys(plan))
