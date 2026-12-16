"""Correlate normalized evidence, score competing hypotheses, and recommend read-only next steps."""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import UTC, datetime
from typing import Any

from app.agents.report import scrub
from app.evidence.calc import (
    error_rate,
    growth,
    interval_seconds,
    percentile,
    pool_capacity,
    series_summary,
    session_breakdown,
)
from app.evidence.diagnostics import plan_test
from app.evidence.grounding import (
    enforce,
    index_target,
    is_explain,
    is_index_metadata,
    is_lock_blocking,
    is_lock_wait,
    is_measured_query,
    is_sql_filter,
    is_unidentified_query_duration,
)
from app.evidence.parsers import (
    DUPLICATE_CAP,
    MAX_EVENTS,
    MAX_SCAN,
    PARSER_VERSION,
    SELECTION_VERSION,
)
from app.evidence.propagate import aware, build_chain, quality_report, read_timeline
from app.evidence.relate import apply_relations, independent_ids
from app.evidence.support import cite, snippet
from app.retrieval.search import hybrid_rank

_INJECTION = re.compile(
    r"(ignore (all|any|previous) instructions|system prompt|you are now|malicious insider)",
    re.IGNORECASE,
)

RULES_VERSION = "evidence-8"

SECTION_KEYS = (
    "overview",
    "severity_and_impact",
    "affected_services",
    "executive_summary",
    "timeline",
    "evidence_analyzed",
    "confirmed_findings",
    "root_cause_hypotheses",
    "most_likely_root_cause",
    "supporting_evidence",
    "contradicting_evidence",
    "confidence_assessment",
    "missing_evidence",
    "immediate_remediation",
    "long_term_corrective_actions",
    "operational_risks",
    "recovery_verification",
    "lessons_learned",
    "hypothesis_challenge",
    "timestamp_limitations",
    "duplicate_clusters",
    "omission_counts",
)

_NEVER_CONFIRM = {
    "measurement_mismatch",
    "suspicious_api_key",
    "credential_exposure",
    "data_exfiltration",
    "authentication_anomaly",
}
_SCORE = {"high": 3, "medium": 2, "low": 1}
_SPECIFICITY = {
    "connection_leak": 10,
    "connection_pool_exhaustion": 9,
    "slow_query": 8,
    "redis_connection_failure": 8,
    "bad_deployment": 7,
    "crash_loop": 7,
    "memory_growth": 6,
    "disk_exhaustion": 6,
    "queue_backlog": 6,
    "autoscaling_failure": 6,
    "upstream_timeout": 5,
    "credential_exposure": 5,
    "suspicious_api_key": 5,
    "network_failure": 4,
    "dns_failure": 8,
    "tcp_connect_failure": 8,
    "tls_certificate_expired": 8,
    "storage_latency": 9,
    "authentication_anomaly": 5,
    "packet_loss": 8,
    "cpu_saturation": 7,
    "lock_contention": 7,
    "missing_index": 8,
    "timestamp_conflict": 6,
    "data_exfiltration": 5,
    "measurement_mismatch": 3,
    "replication_lag": 5,
}

_AGENT_KINDS = {
    "database_analyst": {
        "pool_config",
        "too_many_connections",
        "leak_phrase",
        "connection_sample",
        "slow_query",
        "lock_wait",
        "lock_blocking",
        "db_active",
        "replica_lag",
        "pool_timeout",
        "queuepool_limit",
        "checkout",
        "checkin",
        "sql_statement",
        "explain_plan",
        "index_metadata",
    },
    "infrastructure_analyst": {"memory_sample", "oom", "crash_loop", "disk_full", "network", "packet_loss", "replicas", "scale_failed", "queue", "cpu"},
    "security_analyst": {"auth_failure", "api_key", "privilege", "new_location_login", "exfil"},
    "deployment_investigator": {"deploy"},
    "trace_analyst": {"slow_span", "upstream_timeout"},
    "metrics_analyst": {"memory_sample", "cpu", "replicas", "traffic", "app_pool", "queue"},
    "log_analyst": {
        "error",
        "too_many_connections",
        "redis_down",
        "upstream_timeout",
        "slow_query",
        "network",
        "retry",
        "queuepool_limit",
        "pool_timeout",
        "checkout",
        "checkin",
    },
}


def relevant_evidence(evidence: list[dict], query: str, source_types: set[str] | None = None) -> list[dict]:
    """Keyword rank inside one incident. This does not add a new index."""

    rows = []
    for item in evidence:
        if source_types and item.get("source_type") not in source_types:
            continue
        rows.append({"id": item.get("id"), "text": item.get("content") or "", "item": item})
    if not rows:
        return []
    return [row["item"] for row in hybrid_rank(rows, query)[:8]]


def understand(title: str, description: str, evidence: list[dict]) -> dict[str, Any]:
    """Incident framing. This does not name a root cause."""

    text = f"{title}\n{description}"
    services = sorted(
        {
            str(item.get("service") or (item.get("attributes") or {}).get("service") or "")
            for item in evidence
            if str(item.get("service") or (item.get("attributes") or {}).get("service") or "")
        }
    )
    stamps = [
        str(item.get("timestamp") or (item.get("attributes") or {}).get("event_time") or "")
        for item in evidence
        if item.get("timestamp") or (item.get("attributes") or {}).get("event_time")
    ]
    symptoms = []
    lowered = text.lower()
    for label, token in (
        ("errors", "error"),
        ("timeouts", "timeout"),
        ("latency", "latency"),
        ("connection pressure", "connection"),
        ("failed deploys", "deploy"),
    ):
        if token in lowered:
            symptoms.append(label)
    missing = []
    kinds = {str(item.get("source_type") or "") for item in evidence}
    if "log" not in kinds:
        missing.append("Application or database logs covering the failure window.")
    if "metric" not in kinds:
        missing.append("A metric export for the same window as the logs.")
    if "deployment" not in kinds and "deploy" in lowered:
        missing.append("The deployment record for the release named in the account.")
    return {
        "symptoms": symptoms,
        "services": services,
        "environment": _first_attr(evidence, "environment"),
        "event_times": sorted(stamp for stamp in stamps if stamp)[:8],
        "missing": missing,
        "impact": "",
    }


def specialist_summary(agent: str, evidence: list[dict]) -> tuple[str, list[str]]:
    """Cite this specialist's own events. Correlation still runs once, later."""

    items = _causal(evidence)
    kinds = _AGENT_KINDS.get(agent)
    signals = []
    for item in items:
        for signal in _signals(item):
            if kinds is None or signal["kind"] in kinds:
                signals.append(signal)
    ids = _ids(signals)[:8]
    if not signals:
        fallback = [str(item.get("id")) for item in items if item.get("id")]
        if not evidence:
            return f"No evidence was attached for {agent}. Nothing was invented.", []
        return f"{agent} found no pattern in its slice. No telemetry was invented.", fallback[:6]
    detail = signals[0]["detail"]
    extra = ""
    if agent == "database_analyst" and any(signal["kind"] in {"pool_config", "connection_sample", "too_many_connections"} for signal in signals):
        if not any(signal["kind"] == "db_active" for signal in signals):
            extra = " PostgreSQL state was not attached. pg_stat_activity would separate active, idle, and idle-in-transaction sessions."
    if agent == "security_analyst":
        extra = " Suspicious activity is not a confirmed breach."
    if agent == "deployment_investigator":
        extra = " A deploy that only precedes errors is a temporal relationship, not proof of cause."
    return scrub(f"{agent} cited {len(ids)} record(s). {detail[:280]}{extra}"), ids


_AGENTS = {
    "connection_pool_exhaustion": {"database_analyst", "log_analyst"},
    "connection_leak": {"database_analyst", "log_analyst"},
    "slow_query": {"database_analyst", "log_analyst", "trace_analyst"},
    "missing_index": {"database_analyst"},
    "lock_contention": {"database_analyst"},
    "upstream_timeout": {"trace_analyst", "log_analyst"},
    "redis_connection_failure": {"log_analyst", "infrastructure_analyst"},
    "memory_growth": {"infrastructure_analyst", "metrics_analyst"},
    "crash_loop": {"infrastructure_analyst"},
    "bad_deployment": {"deployment_investigator"},
    "suspicious_api_key": {"security_analyst"},
    "credential_exposure": {"security_analyst"},
    "disk_exhaustion": {"infrastructure_analyst"},
    "network_failure": {"infrastructure_analyst", "log_analyst"},
    "measurement_mismatch": {"database_analyst", "metrics_analyst"},
    "autoscaling_failure": {"infrastructure_analyst", "metrics_analyst"},
    "queue_backlog": {"log_analyst", "metrics_analyst"},
}


def analyze_evidence(
    evidence: list[dict],
    *,
    title: str = "",
    description: str = "",
    detected_at: str = "",
) -> dict[str, Any] | None:
    """Build hypotheses from stored evidence only. Returns None when there is nothing to score."""

    started = time.perf_counter()
    items = _causal(evidence)
    if not items:
        return None
    items, relations, skew = apply_relations(items)
    signals = []
    for item in items:
        signals.extend(_signals(item))
    if not signals and not skew:
        return None
    calculations = _calculations(signals, items)
    conflicts = _conflicts(signals)
    grouped = _group(signals)
    hypotheses = _hypotheses(grouped, calculations, conflicts, signals, skew)
    hypotheses = _evaluate(hypotheses, signals, conflicts)
    hypotheses = _prefer_lock(hypotheses, grouped)
    hypotheses = enforce(hypotheses, items)
    if not hypotheses:
        return None
    chain, rejected_cycles = build_chain(signals)
    _assign_roles(hypotheses, chain)
    _rank(hypotheses, items)
    _prefer_trigger(hypotheses, chain, items)
    challenged = challenge(hypotheses, items)
    if challenged.get("ranking_changed"):
        _rank(hypotheses, items)
        _prefer_trigger(hypotheses, chain, items)
    _label_support(hypotheses, items, relations)
    leading = hypotheses[0]
    supported = [item for item in hypotheses if _decision(item, items) == "supported"]
    linked = {
        edge["to_category"]
        for edge in chain
        if edge["relation"] == "triggers"
        and any(item["category"] == edge["from_category"] and item in supported for item in hypotheses)
    }
    separate = [item for item in supported if item["category"] not in linked]
    contradictory = _categories_conflict(separate)
    shared = any(
        set(left["supporting"]) & set(right["supporting"])
        for left in separate
        for right in separate
        if left is not right
    )
    if len(separate) >= 2 and not contradictory and not shared:
        decision = "multiple"
    else:
        decision = _decision(leading, items)
    timeline = _timeline(items)
    timeline_reading = read_timeline(items, signals, chain)
    quality = quality_report(evidence, relations)
    diagnostics = plan_test(hypotheses)
    _note_quality(leading, quality, relations, evidence)
    requests = _requests(hypotheses, conflicts, timeline)
    recommendations = _recommendations(leading, calculations)
    understanding = understand(title, description, evidence)
    omissions = _omissions(evidence)
    timestamp_notes = [item for item in skew if item.get("kind") in {"clock_skew", "timezone_unknown"}]
    sections = _sections(
        title=title or "Incident",
        description=description,
        detected_at=detected_at,
        understanding=understanding,
        hypotheses=hypotheses,
        timeline=timeline,
        conflicts=conflicts,
        requests=requests,
        recommendations=recommendations,
        decision=decision,
        evidence=items,
        challenge=challenged,
        relations=relations,
        omissions=omissions,
        timestamp_notes=timestamp_notes,
    )
    recovery = _recovery_observation(signals, timeline_reading)
    claims = _material_claims(
        leading,
        items,
        timeline=timeline,
        chain=chain,
        recovery=recovery,
        recommendations=recommendations,
        conflicts=conflicts,
        calculations=calculations,
        signals=signals,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)
    fingerprint = _fingerprint(items)
    fingerprint["support_label"] = leading["details"].get("support_label") or ""
    fingerprint["leading_category"] = leading["category"]
    return {
        "hypotheses": hypotheses,
        "timeline": timeline,
        "conflicts": conflicts + [item for item in skew if item.get("kind") == "clock_skew"],
        "evidence_requests": requests,
        "understanding": understanding,
        "recommendations": recommendations,
        "calculations": calculations,
        "decision": decision,
        "category": leading["category"] if decision in {"supported", "multiple"} else None,
        "leading_category": leading["category"],
        "claims": claims,
        "report_sections": sections,
        "challenge": challenged,
        "relations": relations,
        "omissions": omissions,
        "timestamp_notes": timestamp_notes,
        "duration_ms": duration_ms,
        "propagation": chain,
        "rejected_cycles": rejected_cycles,
        "timeline_reading": timeline_reading,
        "diagnostics": diagnostics,
        "quality": quality,
        "fingerprint": fingerprint,
        "selection": _selection_summary(evidence),
        "processing": _processing_summary(evidence),
        "recovery_observation": recovery,
        "usage": {"input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0},
    }


def _fingerprint(items: list[dict]) -> dict[str, Any]:
    """Hash the factual rows. Narrative text is not part of this value."""

    rows = [
        {
            "id": str(item.get("id") or ""),
            "content_hash": hashlib.sha256((item.get("content") or "").encode()).hexdigest(),
        }
        for item in items
    ]
    rows.sort(key=lambda row: row["id"])
    payload = json.dumps(
        {
            "rules_version": RULES_VERSION,
            "parser_version": PARSER_VERSION,
            "selection_version": SELECTION_VERSION,
            "scan_cap": MAX_SCAN,
            "event_cap": MAX_EVENTS,
            "duplicate_cap": DUPLICATE_CAP,
            "rows": rows,
        },
        separators=(",", ":"),
        sort_keys=True,
    )
    return {
        "rules_version": RULES_VERSION,
        "parser_version": PARSER_VERSION,
        "selection_version": SELECTION_VERSION,
        "value": hashlib.sha256(payload.encode()).hexdigest(),
        "evidence_ids": [row["id"] for row in rows],
    }


def _selection_summary(evidence: list[dict]) -> dict[str, Any] | None:
    examined = stored = omitted = copies = 0
    reasons: set[str] = set()
    found = False
    for item in evidence:
        selection = (item.get("attributes") or {}).get("selection")
        if not isinstance(selection, dict):
            continue
        found = True
        examined += int(selection.get("examined") or 0)
        stored += int(selection.get("stored") or 0)
        omitted += int(selection.get("omitted") or 0)
        copies += int(selection.get("duplicate_copies_omitted") or 0)
        for reason in selection.get("reasons") or []:
            reasons.add(str(reason))
    if not found:
        return None
    return {
        "examined": examined,
        "stored": stored,
        "omitted": omitted,
        "duplicate_copies_omitted": copies,
        "reasons": sorted(reasons),
    }


def _recovery_observation(signals: list[dict], timeline_reading: list[str]) -> dict[str, Any]:
    """Say what recovery lines show. A recovery line is not a cause and is not full restoration."""

    recovered = [signal for signal in signals if signal.get("kind") == "recovered" and aware(str(signal.get("timestamp") or ""))]
    later_kinds = {"error", "network", "redis_down", "dns_failure", "tcp_connect", "tls_expired", "oom", "too_many_connections"}
    recurring = False
    if recovered:
        first = min(recovered, key=lambda signal: aware(str(signal.get("timestamp") or "")) or datetime.min.replace(tzinfo=UTC))
        start = aware(str(first.get("timestamp") or ""))
        for signal in signals:
            if signal.get("kind") not in later_kinds:
                continue
            moment = aware(str(signal.get("timestamp") or ""))
            if start is not None and moment is not None and moment > start:
                recurring = True
                break
    reading = " ".join(timeline_reading).lower()
    partial = "partial" in reading
    return {
        "recovery_line": bool(recovered),
        "partial": partial,
        "recurring": recurring,
        "complete": bool(recovered) and not recurring and not partial,
    }


def _processing_summary(evidence: list[dict]) -> dict[str, Any] | None:
    source = examined = unseen = 0
    status = "complete"
    found = False
    for item in evidence:
        attrs = item.get("attributes") or {}
        if attrs.get("role") != "parent":
            continue
        if attrs.get("source_lines") is None and attrs.get("lines_seen") is None:
            continue
        found = True
        source += int(attrs.get("source_lines") or 0)
        examined += int(attrs.get("lines_seen") or 0)
        unseen += int(attrs.get("lines_not_examined") or 0)
        if attrs.get("processing_status") == "partial":
            status = "partial"
    if not found:
        return None
    return {
        "source_lines": source,
        "lines_examined": examined,
        "lines_not_examined": unseen,
        "processing_status": status,
    }


def _rank(hypotheses: list[dict], items: list[dict]) -> None:
    hypotheses.sort(
        key=lambda item: (
            -_SCORE[item["confidence"]],
            -len(independent_ids(item["supporting"], items)),
            -len(item["supporting"]),
            -_SPECIFICITY.get(item["category"], 0),
        )
    )
    for index, item in enumerate(hypotheses, start=1):
        item["rank"] = index
        item["details"]["rank_reason"] = (
            f"Rank {index} from evidence strength {item['confidence']}, "
            f"{len(item['supporting'])} cited rows, and how specific the category is."
        )
        item["details"]["hypothesis_id"] = f"h-{item['category']}"


def _label_support(hypotheses: list[dict], items: list[dict], relations: list[dict]) -> None:
    """Name how well the stored rows support a hypothesis. This is not a probability."""

    duplicates = {item["evidence_id"] for item in relations if item.get("duplicate_of")}
    for item in hypotheses:
        support = item.get("supporting") or []
        clusters = independent_ids(support, items)
        mostly_duplicates = bool(support) and sum(1 for evidence_id in support if evidence_id in duplicates) * 2 > len(support)
        classification = item["details"].get("classification")
        verification_status = item["details"].get("verification_status")
        if item["category"] in _NEVER_CONFIRM:
            label = "unconfirmed"
        elif item.get("contradicting") and item["confidence"] == "low":
            label = "contradicted"
        elif verification_status == "insufficient_evidence":
            label = "insufficient_evidence"
        elif verification_status == "supported_inference":
            label = "weakly_supported"
        elif verification_status == "rejected":
            label = "contradicted"
        elif verification_status == "hypothesis":
            label = "unconfirmed"
        elif not support or (classification not in {"observed", "derived"} and not clusters):
            label = "insufficient_evidence"
        elif item["confidence"] == "high" and len(clusters) >= 2 and not mostly_duplicates and not item.get("contradicting"):
            label = "strongly_supported"
        elif mostly_duplicates or item["confidence"] == "low":
            label = "weakly_supported"
        elif item["confidence"] in {"high", "medium"}:
            label = "moderately_supported"
        else:
            label = "insufficient_evidence"
        item["details"]["support_label"] = label


def _assign_roles(hypotheses: list[dict], chain: list[dict]) -> None:
    triggers = {edge["from_category"] for edge in chain if edge["relation"] == "triggers"}
    consequences = {edge["to_category"] for edge in chain if edge["relation"] == "triggers"}
    security = {
        "suspicious_api_key": "suspicious",
        "credential_exposure": "suspicious",
        "data_exfiltration": "unconfirmed",
    }
    for item in hypotheses:
        if item["category"] in triggers:
            role = "trigger"
        elif item["category"] in consequences:
            role = "consequence"
        elif item["category"] == "bad_deployment":
            role = "temporal"
        else:
            role = "contributing"
        item["details"]["role"] = role
        if item["category"] in security:
            item["details"]["security_status"] = security[item["category"]]


def _prefer_trigger(hypotheses: list[dict], chain: list[dict], items: list[dict]) -> None:
    """A supported upstream trigger outranks the pressure it precedes."""

    if not hypotheses:
        return
    leader = hypotheses[0]
    for edge in chain:
        if edge["relation"] != "triggers" or edge["to_category"] != leader["category"]:
            continue
        source = next((item for item in hypotheses if item["category"] == edge["from_category"]), None)
        if source is None or _decision(source, items) != "supported":
            continue
        hypotheses.remove(source)
        hypotheses.insert(0, source)
        break
    for index, item in enumerate(hypotheses, start=1):
        item["rank"] = index
        reason = (
            f"Rank {index} from evidence strength {item['confidence']}, "
            f"{len(item['supporting'])} cited rows, and how specific the category is."
        )
        if index == 1 and item["details"].get("role") == "trigger":
            reason += " An earlier cited dependency precedes the later pressure, so the trigger is ranked first."
        item["details"]["rank_reason"] = reason


def _note_quality(leading: dict, quality: list[dict], relations: list[dict], evidence: list[dict]) -> None:
    """Record a limit when support is mostly copies or comes from a truncated file. Confidence stays as scored."""

    duplicates = {item["evidence_id"] for item in relations if item.get("duplicate_of")}
    support = leading.get("supporting") or []
    notes: list[str] = []
    if support and sum(1 for evidence_id in support if evidence_id in duplicates) * 2 > len(support):
        notes.append("Most cited rows repeat another row, so they are not independent observations.")
    by_id = {item.get("id"): item for item in evidence}
    truncated = False
    for evidence_id in support:
        filename = ((by_id.get(evidence_id) or {}).get("attributes") or {}).get("filename")
        if any(item.get("filename") == filename and (item.get("omitted_events") or 0) > 0 for item in quality):
            truncated = True
    if truncated:
        notes.append("Some cited rows come from a file that omitted lines. Those omitted lines were not read.")
    if notes:
        existing = leading["details"].get("limitation") or ""
        leading["details"]["limitation"] = (existing + " " + " ".join(notes)).strip()


def _categories_conflict(hypotheses: list[dict]) -> bool:
    for left in hypotheses:
        for right in hypotheses:
            if left is right:
                continue
            if set(left.get("contradicting") or []) & set(right.get("supporting") or []):
                return True
    return False


def _causal(evidence: list[dict]) -> list[dict]:
    rows = []
    for item in evidence:
        if item.get("source_type") in {"report", "history", "image"}:
            continue
        content = item.get("content") or ""
        attributes = item.get("attributes") or {}
        if _INJECTION.search(content):
            continue
        if attributes.get("role") == "parent" and int(attributes.get("child_count") or 0) > 0:
            continue
        if not item.get("id"):
            continue
        rows.append(item)
    return rows


def _first_attr(evidence: list[dict], key: str) -> str:
    for item in evidence:
        value = (item.get("attributes") or {}).get(key)
        if value:
            return str(value)
    return ""


def _numbers(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    patterns = {
        "instances": r"(?<![a-z_])(?:instances|instance_count)\"?\s*[:=]\s*(\d+)",
        "per_instance": r"(?:pool_size|max_pool_size|connections_per_instance)\"?\s*[:=]\s*(\d+)",
        "database_max": r"(?:max_connections|postgres_max_connections)\"?\s*[:=]\s*(\d+)",
        "pool_used": r"(?:pool_used|app_pool_used)\s*[:=]\s*(\d+)",
        "pool_max": r"(?:pool_max|app_pool_max)\s*[:=]\s*(\d+)",
        "active_connections": r"(?:active_connections|pg_active)\s*[:=]\s*(\d+)",
        "connections_total": r"connections_total\s*[:=]\s*(\d+)",
        "active": r"(?<![a-z_])active\s*[:=]\s*(\d+)",
        "idle": r"(?<![a-z_])idle\s*[:=]\s*(\d+)",
        "duration_ms": r"(?<![a-z_])duration(?:_ms)?\s*[:=]\s*(\d+)",
        "held_ms": r"held_duration_ms\s*[:=]\s*(\d+)",
        "checkout_duration_ms": r"checkout_duration_ms\s*[:=]\s*(\d+)",
        "memory_mb": r"memory_mb\s*[:=]\s*(\d+)",
        "disk": r"disk_used_percent\s*[:=]\s*(\d+)",
        "desired_replicas": r"desired_replicas\s*[:=]\s*(\d+)",
        "ready_replicas": r"ready_replicas\s*[:=]\s*(\d+)",
        "queue_depth": r"queue_depth\s*[:=]\s*(\d+)",
        "lag": r"(?:consumer_lag_seconds|lag_seconds|replica_lag_seconds)\s*[:=]\s*(\d+)",
        "workers": r"worker_count\s*[:=]\s*(\d+)",
        "request_rate": r"request_rate\s*[:=]\s*(\d+)",
        "cpu": r"cpu_(?:used_)?percent\s*[:=]\s*(\d+)",
        "io_wait": r"io_wait_percent\s*[:=]\s*(\d+)",
        "disk_latency_ms": r"disk_latency_ms\s*[:=]\s*(\d+)",
        "bytes_sent": r"bytes_sent\s*[:=]\s*(\d+)",
        "errors": r"(?<![a-z_])errors\s*[:=]\s*(\d+)",
        "requests": r"(?<![a-z_])requests\s*[:=]\s*(\d+)",
        "idle_in_transaction": r"idle_in_transaction\s*[:=]\s*(\d+)",
        "checked_out": r"checked_out\s*[:=]\s*(\d+)",
        "checked_in": r"checked_in\s*[:=]\s*(\d+)",
        "checkout_wait_ms": r"checkout_wait_ms\s*[:=]\s*(\d+)",
        "pool_timeout": r"pool_timeout\s*[:=]\s*(\d+)",
        "worker_concurrency": r"worker_concurrency\s*[:=]\s*(\d+)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, text, re.I)
        if match:
            found[key] = int(match.group(1))
    return found


def _signals(item: dict) -> list[dict]:
    text = item.get("content") or ""
    lowered = text.lower()
    numbers = _numbers(text)
    numbers.update({key: int(value) for key, value in (item.get("attributes") or {}).items() if key in {
        "instances", "per_instance", "database_max", "pool_used", "pool_max", "duration_ms", "memory_mb"
    } and isinstance(value, (int, float))})
    found: list[dict] = []

    def add(kind: str, detail: str, **extra: Any) -> None:
        found.append(
            {
                "kind": kind,
                "evidence_id": item["id"],
                "detail": scrub(detail),
                "timestamp": item.get("timestamp") or (item.get("attributes") or {}).get("event_time") or "",
                "numbers": numbers,
                "service": str((item.get("attributes") or {}).get("service") or item.get("service") or ""),
                "trace_id": str((item.get("attributes") or {}).get("trace_id") or ""),
                "request_id": str((item.get("attributes") or {}).get("request_id") or ""),
                **extra,
            }
        )

    if {"instances", "per_instance", "database_max"} <= set(numbers):
        calc = pool_capacity(numbers["instances"], numbers["per_instance"], numbers["database_max"])
        add("pool_config", calc["expression"], calculation=calc)
    if re.search(r"too many clients|too many connections|remaining connection slots|connection pool exhausted", lowered):
        add("too_many_connections", text)
    if numbers.get("pool_timeout") is not None or re.search(r"pool timeout|checkout timeout", lowered):
        add("pool_timeout", text)
    if re.search(r"\bretr(?:y|ies|ied)\b|worker_concurrency|concurrency=", lowered):
        add("retry", text)
    if "connection leak" in lowered or "connection not returned" in lowered or "idle in transaction" in lowered:
        add("leak_phrase", text)
    if numbers.get("idle") is not None and numbers.get("active") is not None and numbers.get("connections_total") is not None:
        add("connection_sample", text, sample=numbers)
    if is_lock_wait(text):
        add("lock_wait", text)
    if is_lock_blocking(text):
        add("lock_blocking", text)
    if is_measured_query(text):
        add("slow_query", text)
    elif is_unidentified_query_duration(text):
        add("unidentified_query_duration", text)
    if is_sql_filter(text):
        add("sql_statement", text)
    if is_explain(text):
        add("explain_plan", text)
    if is_index_metadata(text):
        add("index_metadata", text)
    if re.search(r"connection checked out|checked out connection|database connection checkout", lowered):
        add("checkout", text)
    if re.search(r"returned to the pool|connection check-?in\b", lowered):
        add("checkin", text)
    if "graph execution" in lowered:
        add("graph_execution", text)
    if re.search(r"queuepool limit of size\s+\d+", lowered) and re.search(r"reached|timed out|exhaust", lowered):
        add("queuepool_limit", text)
    if numbers.get("duration_ms", 0) >= 1500 and "span " in lowered and "error=true" in lowered.replace(" ", ""):
        add("slow_span", text)
    if re.search(r"upstream timed out|deadline exceeded|context deadline|dependency timeout|status=504", lowered):
        add("upstream_timeout", text)
    if "redis" in lowered and not re.search(r"\bping ok\b", lowered) and re.search(
        r"refused|econnrefused|6379|connection reset|loading redis|unavailable|connection failed", lowered
    ):
        add("redis_down", text)
    if numbers.get("memory_mb") is not None:
        add("memory_sample", text, sample=numbers["memory_mb"])
    if "oomkilled" in lowered or "out of memory" in lowered:
        add("oom", text)
    if "crashloopbackoff" in lowered or "back-off restarting" in lowered:
        add("crash_loop", text)
    if re.search(r"deployment started|deployed revision|revision [0-9a-f]{6,}", lowered) or "diff --git" in lowered:
        add("deploy", text)
    if re.search(r"failed login|invalid api key|status=401|http 401|unauthorized", lowered):
        add("auth_failure", text)
    if re.search(r"api[_ ]?key", lowered) and re.search(r"401|unauthorized|new ip|unusual", lowered):
        add("api_key", text)
    if re.search(r"privilege|granted admin|role changed", lowered):
        add("privilege", text)
    if re.search(r"successful login|accepted password|authentication succeeded", lowered) and re.search(
        r"new country|new geo|unusual location|country=", lowered
    ):
        add("new_location_login", text)
    if "no space left" in lowered or numbers.get("disk", 0) >= 95:
        add("disk_full", text)
    if re.search(r"network is unreachable|no route to host|name or service not known|temporary failure in name resolution|i/o timeout", lowered):
        if "redis" not in lowered:
            add("network", text)
    if re.search(r"temporary failure in name resolution|name or service not known|nxdomain|dns lookup failed", lowered):
        add("dns_failure", text)
    if (
        "redis" not in lowered
        and "queuepool" not in lowered
        and "pool timeout" not in lowered
        and "checkout timeout" not in lowered
        and re.search(r"connection timed out|tcp connect timeout|etimedout|connect timeout", lowered)
    ):
        add("tcp_connect", text)
    if re.search(r"certificate has expired|certificate expired|x509: certificate|tls handshake", lowered):
        add("tls_expired", text)
    if numbers.get("io_wait") is not None or numbers.get("disk_latency_ms") is not None or re.search(
        r"iowait|io wait", lowered
    ):
        add("storage_latency", text)
    if numbers.get("pool_used") is not None and numbers.get("pool_max") is not None:
        add("app_pool", text, sample=numbers)
    if numbers.get("active_connections") is not None:
        add("db_active", text, sample=numbers)
    if numbers.get("desired_replicas") is not None and numbers.get("ready_replicas") is not None:
        add("replicas", text, sample=numbers)
    if numbers.get("request_rate") is not None:
        add("traffic", text, sample=numbers["request_rate"])
    if "failed to scale" in lowered or "hpa" in lowered and "fail" in lowered:
        add("scale_failed", text)
    if numbers.get("queue_depth", 0) >= 1000 or numbers.get("lag", 0) >= 300:
        add("queue", text, sample=numbers)
    if numbers.get("cpu", 0) >= 90:
        add("cpu", text, sample=numbers["cpu"])
    if re.search(r"packet loss|packets dropped", lowered):
        add("packet_loss", text)
    if re.search(r"exfiltrat|unusual outbound", lowered) or numbers.get("bytes_sent", 0) >= 100_000_000:
        add("exfil", text)
    if "replication lag" in lowered or numbers.get("lag", 0) >= 30 and "replica" in lowered:
        add("replica_lag", text)
    if re.search(r"\brecovered\b|error_rate\s*[:=]\s*0", lowered):
        add("recovered", text)
    if re.search(r"\bhealthy\b", lowered) and re.search(r"\bhost=", lowered):
        add("healthy", text)
    if re.search(r"\b(ERROR|FATAL|exception|nullpointer)\b", text):
        add("error", text)
    return found


def _calculations(signals: list[dict], items: list[dict]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for signal in signals:
        if signal["kind"] == "pool_config" and signal.get("calculation"):
            found["pool_capacity"] = signal["calculation"]
        sample = signal.get("sample") if isinstance(signal.get("sample"), dict) else None
        if signal["kind"] == "connection_sample" and sample:
            found["sessions"] = session_breakdown(sample, [signal["evidence_id"]])
        if signal["numbers"].get("errors") and signal["numbers"].get("requests"):
            rate = error_rate(signal["numbers"]["errors"], signal["numbers"]["requests"], [signal["evidence_id"]])
            if rate:
                found["error_rate"] = rate
    durations = [
        float(signal["numbers"]["duration_ms"])
        for signal in signals
        if signal["numbers"].get("duration_ms")
    ]
    if durations:
        ranked = percentile(durations, 95, _ids(signals))
        if ranked:
            found["latency_p95"] = ranked
    memories = [signal["sample"] for signal in signals if signal["kind"] == "memory_sample" and isinstance(signal.get("sample"), int)]
    if len(memories) >= 2:
        changed = growth(memories[0], memories[-1], "MB", _ids([signal for signal in signals if signal["kind"] == "memory_sample"]))
        if changed:
            found["memory_growth"] = changed
    queues = [signal for signal in signals if signal["kind"] == "queue" and isinstance(signal.get("sample"), dict)]
    if len(queues) >= 2 and queues[0]["sample"].get("queue_depth") is not None:
        changed = growth(queues[0]["sample"]["queue_depth"], queues[-1]["sample"]["queue_depth"], "messages", _ids(queues))
        if changed:
            found["queue_growth"] = changed
    deploys = [signal for signal in signals if signal["kind"] == "deploy" and signal.get("timestamp")]
    errors = [signal for signal in signals if signal["kind"] == "error" and signal.get("timestamp")]
    if deploys and errors:
        gap = interval_seconds(deploys[0]["timestamp"], errors[0]["timestamp"], [deploys[0]["evidence_id"], errors[0]["evidence_id"]])
        if gap:
            found["deploy_interval"] = gap
    for kind, unit, picker in (
        ("memory_sample", "MB", lambda signal: signal.get("sample") if isinstance(signal.get("sample"), (int, float)) else None),
        ("cpu", "percent", lambda signal: signal.get("sample") if isinstance(signal.get("sample"), (int, float)) else None),
        ("connection_sample", "connections", lambda signal: (signal.get("sample") or {}).get("connections_total") if isinstance(signal.get("sample"), dict) else None),
    ):
        points = [(signal.get("timestamp") or "", float(value)) for signal in signals if signal["kind"] == kind and (value := picker(signal)) is not None]
        points.sort(key=lambda item: item[0])
        summary = series_summary(points, unit, _ids([signal for signal in signals if signal["kind"] == kind]))
        if summary:
            found[f"{kind}_series"] = summary
    del items
    return found


def _conflicts(signals: list[dict]) -> list[dict]:
    app = next((item for item in signals if item["kind"] == "app_pool"), None)
    db = next((item for item in signals if item["kind"] == "db_active"), None)
    if app is None or db is None:
        return []
    app_used = int(app["sample"]["pool_used"])
    db_active = int(db["sample"]["active_connections"])
    if abs(app_used - db_active) < 15:
        return []
    start = app.get("timestamp") or db.get("timestamp") or ""
    return [
        {
            "summary": (
                f"Application monitoring reports {app_used} pool connections and the database snapshot reports "
                f"{db_active} active sessions. Neither figure is treated as the correct one."
            ),
            "evidence_ids": [app["evidence_id"], db["evidence_id"]],
            "possibilities": [
                "The measurements may not refer to the same metric.",
                "One count may include idle connections.",
                "One may measure pool occupancy rather than server sessions.",
                "The timestamps may differ.",
                "Workers may use a separate pool.",
                "Monitoring aggregation may be involved.",
            ],
            "chosen_source": None,
            "request": (
                "Please provide PostgreSQL pg_stat_activity snapshots"
                + (f" covering {start}" if start else "")
                + ", grouped by application_name and state, to distinguish active sessions from idle connections."
            ),
        }
    ]


def _group(signals: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for signal in signals:
        grouped.setdefault(signal["kind"], []).append(signal)
    samples = grouped.get("connection_sample") or []
    if len(samples) >= 3:
        idles = [item["sample"]["idle"] for item in samples]
        actives = [item["sample"]["active"] for item in samples]
        if idles[-1] - idles[0] >= 30 and max(actives) - min(actives) <= 5:
            grouped["leak_series"] = samples
    life = [
        item
        for item in samples
        if isinstance(item.get("sample"), dict) and "checked_out" in item["sample"] and "checked_in" in item["sample"]
    ]
    if len(life) >= 2:
        outs = [item["sample"]["checked_out"] for item in life]
        inns = [item["sample"]["checked_in"] for item in life]
        if outs[-1] - outs[0] >= 10 and inns[-1] - inns[0] <= 1:
            grouped["checkout_leak"] = life
    memories = grouped.get("memory_sample") or []
    if len(memories) >= 3:
        values = [item["sample"] for item in memories]
        if values[-1] > values[0] * 1.5 and all(values[index] <= values[index + 1] for index in range(len(values) - 1)):
            grouped["memory_series"] = memories
    return grouped


def _ids(signals: list[dict]) -> list[str]:
    seen: list[str] = []
    for signal in signals:
        if signal["evidence_id"] not in seen:
            seen.append(signal["evidence_id"])
    return seen


def _hypothesis(
    category: str,
    description: str,
    supporting: list[str],
    *,
    contradicting: list[str] | None = None,
    missing: list[str] | None = None,
    classification: str,
    confidence: str,
    reason: str,
    assumptions: list[str],
    tests: list[str],
    confirm: list[str],
    reject: list[str],
    calculation: dict | None = None,
    relation: str | None = None,
) -> dict[str, Any]:
    relation = relation or {
        "observed": "observed_failure",
        "derived": "derived",
        "inference": "inference",
        "hypothesis": "unverified",
        "missing": "unverified",
    }.get(classification, "unverified")
    return {
        "category": category,
        "description": scrub(description),
        "status": "candidate",
        "supporting": supporting,
        "contradicting": contradicting or [],
        "missing": missing or [],
        "explanation": scrub(reason),
        "confidence": confidence,
        "confidence_reason": reason,
        "details": {
            "classification": classification,
            "relation": relation,
            "assumptions": assumptions,
            "tests": tests,
            "confirm_if": confirm,
            "reject_if": reject,
            "calculation": calculation,
        },
    }


def _hypotheses(
    grouped: dict[str, list[dict]],
    calculations: dict,
    conflicts: list[dict],
    signals: list[dict],
    skew: list[dict] | None = None,
) -> list[dict]:
    built: list[dict] = []
    pool = calculations.get("pool_capacity")
    too_many = grouped.get("too_many_connections") or []
    if pool and pool["potential"] > pool["database_max"] and (too_many or grouped.get("app_pool")):
        support = _ids((grouped.get("pool_config") or []) + too_many + (grouped.get("app_pool") or []))
        built.append(
            _hypothesis(
                "connection_pool_exhaustion",
                (
                    f"Configured capacity is {pool['potential']} connections "
                    f"({pool['instances']} × {pool['per_instance']}) against a database maximum of {pool['database_max']}. "
                    f"{pool['note']} "
                    + ("The logs also report that the server refused connections. " if too_many else "")
                ),
                support,
                classification="derived" if too_many else "inference",
                confidence="high" if too_many else "medium",
                reason="The capacity figure is calculated from cited configuration. Refusal errors are observed separately."
                if too_many
                else "The capacity figure is calculated. Connection refusal was not observed.",
                assumptions=["Each instance can open its full pool at the same time."],
                tests=["Compare pg_stat_activity to the application pool gauge during the error window."],
                confirm=["Server logs show too many connections while the pool is at its configured size."],
                reject=["Observed sessions stay under max_connections and the errors have another source."],
                calculation=pool,
                missing=[] if too_many else ["A server log or pg_stat_activity snapshot from the error window."],
            )
        )
    elif pool and pool["potential"] <= pool["database_max"]:
        built.append(
            _hypothesis(
                "connection_pool_exhaustion",
                (
                    f"Configured capacity is {pool['potential']} against a database maximum of {pool['database_max']}. "
                    "The configured ceiling is not exceeded, so pool capacity is a weak explanation."
                ),
                _ids(grouped.get("pool_config") or []),
                contradicting=_ids(grouped.get("pool_config") or []),
                classification="derived",
                confidence="low",
                reason="The calculated capacity does not exceed the database maximum.",
                assumptions=[],
                tests=["Check whether a second pool, not this configuration, is opening sessions."],
                confirm=["A different pool size is in effect than the one in this file."],
                reject=["The running configuration matches this file and sessions stay under the maximum."],
                calculation=pool,
            )
        )
    if grouped.get("leak_series") or grouped.get("leak_phrase") or grouped.get("checkout_leak"):
        series = grouped.get("leak_series") or []
        checkout = grouped.get("checkout_leak") or []
        support = _ids(series + checkout + (grouped.get("leak_phrase") or []))
        detail = ""
        if len(series) >= 2:
            detail = (
                f"Idle connections moved from {series[0]['sample']['idle']} to {series[-1]['sample']['idle']} "
                f"while active stayed near {series[-1]['sample']['active']}. "
            )
        elif len(checkout) >= 2:
            detail = (
                f"Checkouts moved from {checkout[0]['sample']['checked_out']} to {checkout[-1]['sample']['checked_out']} "
                f"while check-ins stayed near {checkout[-1]['sample']['checked_in']}. "
            )
        built.append(
            _hypothesis(
                "connection_leak",
                detail + "Sessions are accumulating without a matching rise in active work. That pattern fits a connection that is not returned.",
                support,
                classification="observed",
                confidence="high" if series or checkout else "medium",
                reason="Idle sessions climb across cited samples while active sessions do not."
                if series
                else "Checkouts rise while check-ins do not.",
                assumptions=["The samples are the same database and the same application name."],
                tests=["Break pg_stat_activity down by state and application_name across the same timestamps."],
                confirm=["Idle or idle-in-transaction sessions grow while request rate stays flat."],
                reject=["The extra sessions are active queries, or they belong to another application."],
                missing=[] if series or checkout else ["Connection samples over time, split by state."],
            )
        )
    direct_pool = (grouped.get("queuepool_limit") or []) + (grouped.get("pool_timeout") or []) + (grouped.get("too_many_connections") or [])
    if direct_pool and not any(item["category"] == "connection_pool_exhaustion" for item in built):
        support = _ids(direct_pool)
        quote = " ".join(direct_pool[0]["detail"].split())[:220]
        built.append(
            _hypothesis(
                "connection_pool_exhaustion",
                f"The connection pool rejected a checkout. {quote}",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="A pool limit, checkout timeout, or connection refusal is in the cited rows. A slow SQL statement was not substituted for it.",
                assumptions=["The cited pool is the one serving the failing requests."],
                tests=["Compare checkout wait time with pg_stat_activity during the same seconds."],
                confirm=["Checkouts time out or the server refuses connections while the pool is full."],
                reject=["The pool has free connections and the errors come from another layer."],
                missing=[],
            )
        )
    measured = [signal for signal in (grouped.get("slow_query") or []) if is_measured_query(signal.get("detail") or "")]
    if measured:
        support = _ids(measured)
        quotes = [" ".join(signal["detail"].split())[:160] for signal in measured[:3]]
        built.append(
            _hypothesis(
                "slow_query",
                "Measured query execution. " + " ".join(quotes),
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "low",
                reason="The cited row has a SQL statement or an identified slow query and a measured execution duration.",
                assumptions=["The measured statement ran during the incident window."],
                tests=["Compare pg_stat_statements for that statement at the incident time."],
                confirm=["The same statement's execution duration is high at the incident time."],
                reject=["No statement duration is measured and the wait is a pool checkout or a lock."],
            )
        )
    elif grouped.get("unidentified_query_duration"):
        support = _ids(grouped["unidentified_query_duration"])
        built.append(
            _hypothesis(
                "slow_query",
                "A duration was recorded without a SQL statement on the same row. This is not a verified slow query.",
                support,
                classification="hypothesis",
                confidence="low",
                reason="The duration does not identify the statement that ran.",
                assumptions=[],
                tests=["Read the statement text or db.statement for that duration."],
                confirm=["The same row contains the SQL statement and the execution duration."],
                reject=["The duration is a checkout, a hold, a graph interval, or a request interval."],
                missing=["The SQL statement or db.statement on the same row as the duration."],
            )
        )
    elif grouped.get("slow_span"):
        support = _ids(grouped["slow_span"])
        built.append(
            _hypothesis(
                "slow_query",
                "A cited span was long. No SQL statement or measured query duration was attached, so this is not a verified slow query.",
                support,
                classification="inference",
                confidence="low",
                reason="Span duration is not a SQL execution duration.",
                assumptions=[],
                tests=["Read the database span or slow-query log for the same trace."],
                confirm=["A statement on that trace has a measured execution duration."],
                reject=["The span is application time or a connection hold."],
                missing=["A SQL statement or database span with a measured execution duration."],
            )
        )
    sql_rows = grouped.get("sql_statement") or []
    explain_rows = grouped.get("explain_plan") or []
    index_rows = grouped.get("index_metadata") or []
    if sql_rows and explain_rows and index_rows:
        support = _ids(sql_rows + explain_rows + index_rows)
        table, columns = index_target([{"content": signal.get("detail") or ""} for signal in sql_rows + explain_rows + index_rows])
        target = f"{table} ({columns})" if table and columns else table or columns or "the cited table and columns"
        built.append(
            _hypothesis(
                "missing_index",
                (
                    f"The cited plan and index metadata support an index review for {target}. "
                    "The recommendation is limited to those columns."
                ),
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="SQL filters, an EXPLAIN plan, and index metadata are all in the cited rows.",
                assumptions=["The plan is for the statement that was slow during the incident."],
                tests=["Compare the plan's filter columns with pg_indexes for that table."],
                confirm=["EXPLAIN shows a sequential scan on the cited filter and no matching index."],
                reject=["An index already covers the cited filter, or the plan was not for this statement."],
            )
        )
        built[-1]["details"]["index_target"] = target
    if grouped.get("upstream_timeout"):
        support = _ids(grouped["upstream_timeout"])
        built.append(
            _hypothesis(
                "upstream_timeout",
                "The application waited on another service until the call timed out. The dependency is the cited bottleneck, not this process by itself.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 or grouped.get("slow_span") else "medium",
                reason="Timeouts name an upstream call in the cited lines.",
                assumptions=["The timed-out host is a dependency of the failing request."],
                tests=["Read the dependency's latency for the same trace or request id."],
                confirm=["The dependency's own latency matches the client timeout."],
                reject=["The dependency answers quickly and the delay is inside this service."],
            )
        )
    if grouped.get("redis_down"):
        built.append(
            _hypothesis(
                "redis_connection_failure",
                "Clients could not open a connection to Redis. That is a dependency failure, not proof of a data loss.",
                _ids(grouped["redis_down"]),
                classification="observed",
                confidence="high" if len(_ids(grouped["redis_down"])) >= 2 else "medium",
                reason="The cited lines name Redis and a connection failure together.",
                assumptions=["The Redis address in the log is the one this service uses."],
                tests=["Check Redis availability and client latency for the same minute."],
                confirm=["Redis or its network path is unreachable at that timestamp."],
                reject=["Redis answers and the errors are for a different host."],
            )
        )
    if grouped.get("memory_series") or grouped.get("oom"):
        series = grouped.get("memory_series") or []
        support = _ids(series + (grouped.get("oom") or []))
        detail = ""
        if series:
            detail = f"Container memory rose from {series[0]['sample']} MB to {series[-1]['sample']} MB. "
        built.append(
            _hypothesis(
                "memory_growth",
                detail + "Memory moved in one direction across the cited samples. That is growth, not a single spike, and it is not yet proof of a leak in a specific function.",
                support,
                classification="observed",
                confidence="high" if series else "medium",
                reason="The cited samples or the OOM event show memory pressure.",
                assumptions=["The samples are the same container."],
                tests=["Plot RSS for that container against request rate."],
                confirm=["Memory keeps rising while traffic stays flat, or the kernel OOM-kills the container."],
                reject=["Memory follows traffic and returns when traffic drops."],
            )
        )
    if grouped.get("crash_loop"):
        built.append(
            _hypothesis(
                "crash_loop",
                "Kubernetes restarted the container and then backed off. The restart is observed. The reason for the crash still depends on the container's exit evidence.",
                _ids(grouped["crash_loop"]),
                classification="observed",
                confidence="high" if len(_ids(grouped["crash_loop"])) >= 1 and grouped.get("oom") is None else "medium",
                reason="A CrashLoopBackOff or restart backoff is in the cited events.",
                assumptions=["The pod name in the event is the one serving traffic."],
                tests=["Read the previous container logs and the last exit code."],
                confirm=["The same pod keeps exiting and the backoff increases."],
                reject=["A single restart completed and the pod stayed ready."],
                missing=["Previous container logs and the exit code."] if not grouped.get("oom") else [],
            )
        )
    deploys = grouped.get("deploy") or []
    errors = grouped.get("error") or []
    if deploys and errors:
        built.append(
            _hypothesis(
                "bad_deployment",
                (
                    "Errors are cited after a deployment record. The timing is consistent with a regression. "
                    "The diff, when present, shows what changed. It does not by itself prove that change caused the incident."
                ),
                _ids(deploys + errors),
                classification="inference",
                confidence="medium",
                relation="temporal",
                reason="Deploy and error evidence are both present. Causation is not confirmed from timing alone.",
                assumptions=["The error service is the service that was deployed."],
                tests=["Compare error rate in the 30 minutes before and after the revision."],
                confirm=["The new errors start after the revision and are absent on the previous one."],
                reject=["The same errors are present before the revision."],
            )
        )
    if grouped.get("api_key"):
        built.append(
            _hypothesis(
                "suspicious_api_key",
                "Authentication failed repeatedly around an API key. That is suspicious use. It is not a confirmed compromise, and the key value is not repeated here.",
                _ids(grouped["api_key"]),
                classification="hypothesis",
                confidence="medium",
                reason="Failed authentication is observed. Unauthorized access is not.",
                assumptions=["The failures are not a misconfigured client the team already knows about."],
                tests=["Compare source addresses and success counts for that key over the last day."],
                confirm=["A key that should be unused starts succeeding from a new client."],
                reject=["The failures come from a known rollout of a bad client."],
            )
        )
    if grouped.get("new_location_login") or (grouped.get("privilege") and grouped.get("auth_failure")):
        support = _ids((grouped.get("new_location_login") or []) + (grouped.get("privilege") or []))
        if support:
            built.append(
                _hypothesis(
                    "credential_exposure",
                    "A login from an unfamiliar location, or a privilege change next to authentication failures, needs a human review. This is not a confirmed compromise.",
                    support,
                    classification="hypothesis",
                    confidence="medium" if grouped.get("privilege") and grouped.get("new_location_login") else "low",
                    reason="The cited events are suspicious together. They do not prove an account was taken over.",
                    assumptions=["The location or role change was not an approved change window."],
                    tests=["Ask the account owner and compare the source with their known travel or VPN."],
                    confirm=["The owner did not perform the login or the role change."],
                    reject=["The activity matches an approved change or a known VPN."],
                )
            )
    if grouped.get("disk_full"):
        built.append(
            _hypothesis(
                "disk_exhaustion",
                "The cited host reported that the disk was full or at the configured saturation line. Writes will fail while that remains true.",
                _ids(grouped["disk_full"]),
                classification="observed",
                confidence="high" if len(_ids(grouped["disk_full"])) >= 1 else "low",
                reason="The disk message is quoted from stored evidence.",
                assumptions=["The path in the message is a path the service writes to."],
                tests=["Confirm filesystem usage on that node at the same timestamp."],
                confirm=["Usage is at the limit and the service's writes fail with ENOSPC."],
                reject=["The full filesystem is unrelated to the service's data volume."],
            )
        )
    if grouped.get("dns_failure"):
        support = _ids(grouped["dns_failure"])
        built.append(
            _hypothesis(
                "dns_failure",
                "The cited lines are DNS resolution failures. They are not TCP connect timeouts and not an application deadline.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="Name resolution failed in the cited lines. The hop is the resolver, not a later TCP timeout.",
                assumptions=["The name in the log is one the service must resolve."],
                tests=["Compare resolver answers for that name at the cited timestamp."],
                confirm=["The name does not resolve from the failing host at that time."],
                reject=["The name resolves and the failure is a TCP or application timeout."],
            )
        )
    if grouped.get("tcp_connect"):
        support = _ids(grouped["tcp_connect"])
        built.append(
            _hypothesis(
                "tcp_connect_failure",
                "The cited lines are TCP connect timeouts. DNS text is not in these lines, and they are not an application status 504.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="The connect timeout is quoted from stored evidence.",
                assumptions=["The address is a dependency of the failing request."],
                tests=["Check whether the address accepts TCP at the cited time."],
                confirm=["TCP to that address times out while DNS for its name still resolves."],
                reject=["The address accepts TCP and the error is an application timeout."],
            )
        )
    if grouped.get("tls_expired"):
        support = _ids(grouped["tls_expired"])
        built.append(
            _hypothesis(
                "tls_certificate_expired",
                "The cited lines report a certificate expiry or a TLS handshake failure. That is not the same failure as an application timeout.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="Certificate or handshake text is in the cited lines.",
                assumptions=["The certificate is the one presented to the failing client."],
                tests=["Read the certificate not-after time from the cited endpoint."],
                confirm=["The handshake fails until the certificate is renewed, then succeeds."],
                reject=["The certificate is still valid and the error is a TCP or DNS failure."],
            )
        )
    if grouped.get("storage_latency"):
        support = _ids(grouped["storage_latency"])
        waits = [item["numbers"].get("io_wait") for item in grouped["storage_latency"] if item["numbers"].get("io_wait") is not None]
        latencies = [
            item["numbers"].get("disk_latency_ms")
            for item in grouped["storage_latency"]
            if item["numbers"].get("disk_latency_ms") is not None
        ]
        detail = "Cited lines report storage wait or disk latency. That is not a connection-count saturation by itself."
        if waits:
            detail = f"I/O wait reached {waits[-1]} percent. " + detail
        if latencies:
            detail = f"Disk latency reached {latencies[-1]} ms. " + detail
        built.append(
            _hypothesis(
                "storage_latency",
                detail,
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="The storage measurement is in the cited lines. Connection capacity was not substituted for it.",
                assumptions=["The volume in the sample is the one the slow queries read."],
                tests=["Compare disk latency with pg_stat_activity wait events at the same timestamp."],
                confirm=["Queries wait on I/O while connection counts stay under the database maximum."],
                reject=["Disk latency stays low and sessions are refused because the pool is full."],
            )
        )
    if grouped.get("network"):
        dns_present = bool(grouped.get("dns_failure"))
        tcp_present = bool(grouped.get("tcp_connect"))
        kind_note = ""
        if dns_present and tcp_present:
            kind_note = " Both DNS and TCP connect failures are cited, so they stay separate observations."
        elif dns_present:
            kind_note = " At least one cited line is a DNS failure. A route or I/O timeout on another line is not the same hop."
        built.append(
            _hypothesis(
                "network_failure",
                "The cited errors are reachability failures: route, DNS, or I/O timeout. Which hop failed is not identified."
                + kind_note,
                _ids(grouped["network"]),
                classification="observed",
                confidence="high" if len(_ids(grouped["network"])) >= 2 else "low",
                reason="The lines describe the network path, not an application exception.",
                assumptions=["The destination in the log is required for the failing request."],
                tests=["Check routes, DNS, and security groups for that destination at that time."],
                confirm=["Packets or DNS lookups fail at the same timestamp."],
                reject=["The destination answers and the error is local to the process."],
            )
        )
    auth_only = (
        grouped.get("auth_failure")
        and not grouped.get("api_key")
        and not grouped.get("new_location_login")
        and not grouped.get("privilege")
    )
    if auth_only:
        support = _ids(grouped["auth_failure"])
        built.append(
            _hypothesis(
                "authentication_anomaly",
                "Repeated authentication failures are cited next to ordinary successful activity. This is not labeled an attack, and it is not a confirmed compromise.",
                support,
                classification="hypothesis",
                confidence="medium" if len(support) >= 2 else "low",
                reason="Authentication failed in the cited lines. Intent, source, and a stolen credential are not established.",
                assumptions=["The failures are not an already-known client rollout."],
                tests=["Compare the failing accounts with their normal success rate and source addresses."],
                confirm=["The account owner does not recognize the failures."],
                reject=["The failures come from an expired integration the team already rotated."],
            )
        )
    if conflicts:
        built.append(
            _hypothesis(
                "measurement_mismatch",
                conflicts[0]["summary"] + " Possible explanations are listed with the conflict. None of them is selected as fact.",
                list(conflicts[0]["evidence_ids"]),
                classification="inference",
                confidence="medium",
                reason="Two cited measurements of connection state disagree, and the definitions were not shown.",
                assumptions=["The two snapshots were meant to describe the same fleet at about the same time."],
                tests=[conflicts[0]["request"]],
                confirm=["A single snapshot definition reproduces one of the two figures and explains the other."],
                reject=["The two sources use the same definition and the same timestamp and still disagree because of a scrape error."],
                missing=[conflicts[0]["request"]],
            )
        )
    replicas = grouped.get("replicas") or []
    if replicas and replicas[0]["sample"]["desired_replicas"] > replicas[0]["sample"]["ready_replicas"]:
        desired = replicas[0]["sample"]["desired_replicas"]
        ready = replicas[0]["sample"]["ready_replicas"]
        support = _ids(replicas + (grouped.get("scale_failed") or []) + (grouped.get("traffic") or []))
        built.append(
            _hypothesis(
                "autoscaling_failure",
                f"Desired replicas were {desired} and ready replicas were {ready}. Extra capacity was requested and not observed ready.",
                support,
                classification="observed",
                confidence="high" if grouped.get("traffic") or grouped.get("scale_failed") else "medium",
                reason="The replica counts are in the cited evidence.",
                assumptions=["Ready means serving, and desired is the autoscaler target."],
                tests=["Read the autoscaler events for why new pods were not ready."],
                confirm=["Pods stay pending or unready while the target is higher."],
                reject=["Ready catches up within the autoscaler's normal delay."],
            )
        )
    if grouped.get("queue"):
        sample = grouped["queue"][0].get("sample") or {}
        built.append(
            _hypothesis(
                "queue_backlog",
                (
                    f"The queue depth is {sample.get('queue_depth', 'elevated')}"
                    + (f" and consumer lag is {sample.get('lag')} seconds." if sample.get("lag") else ".")
                    + " Work is waiting. The cause of the slow consumers is not in this evidence."
                ),
                _ids(grouped["queue"]),
                classification="observed",
                confidence="high",
                reason="Depth or lag crossed the threshold in the cited sample.",
                assumptions=["The queue name is the one in front of the failing feature."],
                tests=["Compare consumer count and handler duration over the same hour."],
                confirm=["Depth keeps growing while consumers are saturated or stuck."],
                reject=["Depth drains on its own and the user-facing errors have another source."],
            )
        )
    if grouped.get("cpu"):
        support = _ids(grouped["cpu"])
        built.append(
            _hypothesis(
                "cpu_saturation",
                "Cited CPU samples are at or above 90 percent. That is observed utilization, not a configured limit.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="The CPU percentage is in the cited samples.",
                assumptions=["The samples are the same service that is failing."],
                tests=["Compare CPU with request rate for the same host and window."],
                confirm=["CPU stays saturated while the error rate is elevated."],
                reject=["CPU returns to baseline while the errors continue."],
            )
        )
    if grouped.get("lock_wait") or grouped.get("lock_blocking"):
        waiting = grouped.get("lock_wait") or []
        blocking = grouped.get("lock_blocking") or []
        support = _ids(waiting + blocking)
        quote = " ".join((waiting or blocking)[0]["detail"].split())[:180]
        established = bool(blocking)
        built.append(
            _hypothesis(
                "lock_contention",
                (
                    f"Lock contention is cited with a deadlock or a blocking session. {quote}"
                    if established
                    else f"A lock wait is cited. No blocking transaction, pg_locks snapshot, or deadlock was attached. {quote}"
                ),
                support,
                classification="observed" if established else "inference",
                confidence="high" if established and len(support) >= 2 else "medium" if established else "low",
                reason="A deadlock or blocking session is in the cited rows."
                if established
                else "A lock wait without a blocking session is not verified lock contention.",
                assumptions=["The lock is on the relation the failing request uses."],
                tests=["Read pg_stat_activity and pg_locks for the blocking session at that timestamp."],
                confirm=["A session is waiting on a lock held by another session at the incident time."],
                reject=["Lock waits are absent and the errors are connection refusals or timeouts elsewhere."],
                missing=[] if established else ["A blocking transaction, pg_locks snapshot, or deadlock detail from the same window."],
            )
        )
    if grouped.get("packet_loss"):
        support = _ids(grouped["packet_loss"])
        built.append(
            _hypothesis(
                "packet_loss",
                "Cited lines report dropped packets or packet loss. That is a network measurement, not proof of which hop dropped them.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "low",
                reason="Packet loss is named in the cited lines.",
                assumptions=["The reported interface is on the path of the failing requests."],
                tests=["Compare interface drop counters with the application error window."],
                confirm=["Drops increase on that path while requests fail."],
                reject=["Drop counters stay flat and the errors are application exceptions."],
            )
        )
    if grouped.get("exfil"):
        built.append(
            _hypothesis(
                "data_exfiltration",
                "Cited lines show an unusual outbound transfer or an exfiltration hint. This is suspicious. It is not a confirmed compromise.",
                _ids(grouped["exfil"]),
                classification="hypothesis",
                confidence="medium",
                reason="The transfer is observed. Intent and data contents are not.",
                assumptions=["The destination is not an approved integration."],
                tests=["Compare the destination and byte volume with the service's normal egress."],
                confirm=["The owner does not recognize the destination and the volume is abnormal."],
                reject=["The destination is a known backup or partner endpoint."],
            )
        )
    if grouped.get("replica_lag"):
        support = _ids(grouped["replica_lag"])
        built.append(
            _hypothesis(
                "replication_lag",
                "A replica is behind the primary by the cited lag. That delay can make reads look stale. It does not, by itself, explain a stronger independent failure.",
                support,
                classification="observed",
                confidence="high" if len(support) >= 2 else "medium",
                reason="Replication lag is named in the cited rows.",
                assumptions=["The lag is for the replica this service reads."],
                tests=["Compare primary and replica replay position at the same timestamp."],
                confirm=["Replica lag stays elevated while reads return stale rows."],
                reject=["Lag is below the cited threshold and the errors have another source."],
            )
        )
    for item in skew or []:
        if item.get("kind") != "clock_skew":
            continue
        built.append(
            _hypothesis(
                "timestamp_conflict",
                item["summary"] + " The timeline is not reliable until the clocks are explained.",
                list(item["evidence_ids"]),
                classification="inference",
                confidence="medium",
                relation="temporal",
                reason="The same identifier has timestamps that disagree. No timestamp was rewritten.",
                assumptions=["The shared identifier refers to one request or one trace."],
                tests=["Compare collector clocks for the two sources."],
                confirm=["One source's clock is offset by about the cited gap."],
                reject=["The two timestamps describe different events that reused an identifier."],
            )
        )
    # Drop candidates that cite nothing.
    return [item for item in built if item["supporting"]]


def _prefer_lock(hypotheses: list[dict], grouped: dict[str, list[dict]]) -> list[dict]:
    """A lock line without a measured duration is lock contention, not a slow-query finding."""

    lock_ids = set(_ids(grouped.get("lock_wait") or []))
    slow = [signal for signal in (grouped.get("slow_query") or []) if signal["numbers"].get("duration_ms", 0) >= 1000 or "slow query" in signal["detail"].lower()]
    if lock_ids and not slow:
        for item in hypotheses:
            if item["category"] == "slow_query" and set(item["supporting"]) <= lock_ids:
                item["confidence"] = "low"
                item["confidence_reason"] = "The cited lines describe locks. Query duration was not measured."
                item["explanation"] = item["confidence_reason"]
    return hypotheses


def _evaluate(hypotheses: list[dict], signals: list[dict], conflicts: list[dict]) -> list[dict]:
    """Search for disconfirming evidence before rank is trusted."""

    conflict_ids = [evidence_id for conflict in conflicts for evidence_id in conflict["evidence_ids"]]
    deploy_after = _deploy_follows_errors(signals)
    error_ids = [signal["evidence_id"] for signal in signals if signal["kind"] == "error"]
    kept = []
    for item in hypotheses:
        contradicting = list(item.get("contradicting") or [])
        if item["category"] == "connection_pool_exhaustion" and conflict_ids:
            for evidence_id in conflict_ids:
                if evidence_id not in contradicting and evidence_id not in item["supporting"]:
                    contradicting.append(evidence_id)
            item["confidence"] = "low"
            item["confidence_reason"] = "A second connection measurement disagrees, so the pool reading is not confirmed."
            item["explanation"] = item["confidence_reason"]
        if item["category"] != "measurement_mismatch" and conflicts and item["category"] == "connection_pool_exhaustion":
            item["confidence"] = "low"
        if item["category"] == "bad_deployment" and deploy_after:
            for evidence_id in error_ids:
                if evidence_id not in contradicting:
                    contradicting.append(evidence_id)
            item["confidence"] = "low"
            item["confidence_reason"] = (
                "Every cited error is timestamped before the deployment record, so the deploy does not explain them."
            )
            item["explanation"] = item["confidence_reason"]
        if item["category"] in _NEVER_CONFIRM and item["confidence"] == "high":
            item["confidence"] = "medium"
            item["confidence_reason"] = item["confidence_reason"] + " This stays a hypothesis."
        item["contradicting"] = contradicting
        if item["contradicting"] and len(item["contradicting"]) >= len(item["supporting"]) and item["confidence"] != "low":
            item["confidence"] = "low"
            item["confidence_reason"] = "Contradicting evidence is at least as strong as the support."
            item["explanation"] = item["confidence_reason"]
        if item["supporting"]:
            kept.append(item)
    del signals
    return kept


def _deploy_follows_errors(signals: list[dict]) -> bool:
    deploys = [moment for signal in signals if signal["kind"] == "deploy" and (moment := aware(signal.get("timestamp") or ""))]
    errors = [moment for signal in signals if signal["kind"] == "error" and (moment := aware(signal.get("timestamp") or ""))]
    if not deploys or not errors:
        return False
    return max(errors) < min(deploys)


def _decision(leading: dict, items: list[dict] | None = None) -> str:
    status = (leading.get("details") or {}).get("verification_status")
    if status in {"insufficient_evidence", "hypothesis", "rejected", "supported_inference"}:
        return "plausible"
    if leading["category"] in _NEVER_CONFIRM:
        return "plausible"
    support = leading["supporting"]
    clusters = independent_ids(support, items or [])
    if (
        leading["confidence"] == "high"
        and len(clusters) >= 2
        and not leading["contradicting"]
        and leading["details"]["classification"] in {"observed", "derived"}
    ):
        return "supported"
    return "plausible"


def challenge(hypotheses: list[dict], events: list[dict]) -> dict[str, Any]:
    """Ask what would make the leader wrong. This can lower confidence. It does not invent support."""

    if not hypotheses:
        return {"answers": [], "ranking_changed": False}
    leader = hypotheses[0]
    clusters = independent_ids(leader["supporting"], events)
    changed = False
    if (
        len(leader["supporting"]) >= 2
        and len(clusters) < 2
        and leader["confidence"] == "high"
        and leader["category"] not in _NEVER_CONFIRM
    ):
        leader["confidence"] = "medium"
        leader["confidence_reason"] = (
            leader["confidence_reason"] + " Supporting rows are one duplicate cluster, so they count as one observation."
        )
        leader["explanation"] = leader["confidence_reason"]
        leader["details"]["limitation"] = "A repeated copy of the same event is not independent corroboration."
        changed = True
    config_only = leader["category"] == "connection_pool_exhaustion" and leader["details"].get("classification") != "derived"
    alternate = next((item["category"] for item in hypotheses[1:]), None)
    answers = [
        {"question": "What evidence contradicts the leading hypothesis?", "answer": ", ".join(leader["contradicting"]) or "None of the stored rows contradict it."},
        {"question": "What other explanation fits the same evidence?", "answer": alternate or "No second hypothesis had support."},
        {"question": "What observation would disprove the leading hypothesis?", "answer": (leader["details"].get("reject_if") or ["A measurement that disagrees with the cited rows."])[0]},
        {"question": "Is the conclusion based on independent evidence?", "answer": f"{len(clusters)} independent cluster(s) from {len(leader['supporting'])} cited row(s)."},
        {"question": "Are there missing measurements?", "answer": "; ".join(leader.get("missing") or []) or "No extra artifact was required for this hypothesis."},
        {"question": "Is the conclusion relying on an earlier agent's unsupported statement?", "answer": "No. This pass uses stored rows and deterministic calculations only."},
        {
            "question": "Has the system confused a configured limit with observed consumption?",
            "answer": "The pool figure is configured capacity, not observed sessions." if leader["category"] == "connection_pool_exhaustion" or config_only else "The cited figures used for this hypothesis are the ones labeled on the evidence.",
        },
    ]
    return {
        "answers": answers,
        "ranking_changed": changed,
        "leader": leader["category"],
        "independent_clusters": len(clusters),
    }


def _timeline(items: list[dict]) -> list[dict]:
    events = []
    for item in items:
        stamp = item.get("timestamp") or (item.get("attributes") or {}).get("event_time") or ""
        if not stamp:
            continue
        known = (item.get("attributes") or {}).get("timezone_known")
        if known is False or (aware(stamp) is None and not known):
            continue
        events.append(
            {
                "timestamp": stamp,
                "summary": scrub((item.get("content") or "")[:240]),
                "evidence_id": item["id"],
                "timezone": (item.get("attributes") or {}).get("timezone") or "unknown",
                "timezone_known": bool((item.get("attributes") or {}).get("timezone_known")),
            }
        )
    events.sort(key=lambda item: item["timestamp"])
    return events


def _requests(hypotheses: list[dict], conflicts: list[dict], timeline: list[dict]) -> list[dict]:
    requests = []
    for conflict in conflicts:
        requests.append(
            {
                "missing": "A database session snapshot that uses the same definition as the application gauge.",
                "why": conflict["summary"],
                "hypothesis": "measurement_mismatch",
                "artifact": conflict["request"],
                "time_range": _range(timeline),
            }
        )
    for item in hypotheses:
        for missing in item.get("missing") or []:
            if any(existing["artifact"] == missing for existing in requests):
                continue
            requests.append(
                {
                    "missing": missing,
                    "why": item["confidence_reason"],
                    "hypothesis": item["category"],
                    "artifact": missing,
                    "time_range": _range(timeline),
                }
            )
    return requests


def _range(timeline: list[dict]) -> str:
    if not timeline:
        return ""
    return f"{timeline[0]['timestamp']} to {timeline[-1]['timestamp']}"


def _recommendations(leading: dict, calculations: dict) -> list[dict]:
    category = leading["category"]
    pool = calculations.get("pool_capacity") or {}
    specific = {
        "connection_pool_exhaustion": (
            f"Lower per-instance pool size or raise max_connections so {pool.get('potential', 'the configured total')} cannot exceed the database limit. Do not raise max_connections until the cited budget shows headroom.",
            "Apply the pool change on one instance first.",
            "Watch refused-connection errors and pg_stat_activity for 15 minutes.",
        ),
        "connection_leak": (
            "Identify the code path that checks out a connection and does not return it, using the idle-session growth in the evidence.",
            "Restarting the process drops idle sessions and hides the leak until it returns.",
            "Confirm idle sessions stop growing after the path returns connections.",
        ),
        "slow_query": (
            "Capture the cited statement's plan before changing the query. Duration alone does not identify the access path.",
            "Changing the statement can shift load onto another query.",
            "The cited statement's execution duration drops.",
        ),
        "missing_index": (
            "Review an index only for the table and columns named in the cited plan and index metadata.",
            "A new index can slow writes. Review it on a replica or a quiet window.",
            "EXPLAIN for the cited statement stops scanning those filter columns.",
        ),
        "upstream_timeout": (
            "Check the cited dependency's error rate and latency before changing this service's timeout.",
            "Raising the client timeout can pile up threads if the dependency stays slow.",
            "Client timeouts fall only after the dependency's latency falls.",
        ),
        "redis_connection_failure": (
            "Restore reachability to the cited Redis address. Do not flush data as part of this step.",
            "A failover can drop in-flight commands.",
            "New client errors for that address stop.",
        ),
        "memory_growth": (
            "Capture a heap or profile from the cited container before raising the memory limit.",
            "A higher limit delays an OOM. It does not fix growth.",
            "Memory stops climbing while traffic stays at the cited level.",
        ),
        "crash_loop": (
            "Read the previous container log and exit code before changing the image.",
            "A rollout of an untested image can keep the loop going.",
            "The pod stays ready and the backoff event stops.",
        ),
        "bad_deployment": (
            "Compare the cited revision with the previous one. Roll back only if the error timing lines up and a human approves it.",
            "A rollback also removes any fix that shipped in the same revision.",
            "The error signature that started after the revision disappears.",
        ),
        "suspicious_api_key": (
            "Review the cited key's recent clients. Disable it only after confirming it is not a known integration.",
            "Disabling a live key will fail that integration.",
            "Failed calls from the new client stop, and the owner confirms whether the key should still exist.",
        ),
        "credential_exposure": (
            "Contact the account owner and review the cited login or role change before resetting credentials.",
            "A reset locks the owner out until they recover access.",
            "The owner confirms the activity, or the credential is reset and the new location stops.",
        ),
        "disk_exhaustion": (
            "Free space on the cited volume, starting with files this service can regenerate.",
            "Deleting the wrong path can remove data that is not backed up.",
            "The filesystem drops below the saturation line and writes succeed.",
        ),
        "network_failure": (
            "Trace the cited destination from the failing host: DNS, route, and policy.",
            "Opening a wide network rule to test can expose a port that should stay closed.",
            "The same destination answers from the failing host.",
        ),
        "dns_failure": (
            "Check the cited name at the resolver used by the failing host before changing routes.",
            "Changing a route does not fix a name that does not resolve.",
            "The cited name resolves from the failing host.",
        ),
        "tcp_connect_failure": (
            "Check TCP to the cited address after confirming the name resolves.",
            "A security-group change can open a port that should stay closed.",
            "The cited address accepts a TCP connection.",
        ),
        "tls_certificate_expired": (
            "Read the cited certificate's not-after time before changing application timeouts.",
            "Installing the wrong certificate can break clients that trusted the previous one.",
            "The handshake succeeds after renewal and the cited clients stop failing.",
        ),
        "storage_latency": (
            "Compare disk latency and I/O wait with the cited queries before changing the connection pool.",
            "Raising pool size while the disk is slow can increase the number of waiting queries.",
            "Query time falls when disk latency falls, without a change in connection count.",
        ),
        "authentication_anomaly": (
            "Review the cited accounts with their owners before disabling them.",
            "Disabling a live account locks out the owner.",
            "The owner recognizes the failures, or the failures stop after a credential the owner rotates.",
        ),
        "measurement_mismatch": (
            "Collect the pg_stat_activity snapshot named in the evidence request before changing pool settings.",
            "Changing the pool to match one of the two numbers can make the other source worse.",
            "One definition explains both cited figures.",
        ),
        "autoscaling_failure": (
            "Find why the cited pods did not become ready: quota, image pull, or probes.",
            "Forcing a higher replica count can schedule pods that still fail the same probe.",
            "Ready replicas meet the desired count, or the autoscaler event explains a quota block.",
        ),
        "queue_backlog": (
            "Inspect the cited consumer lag and handler errors before adding workers.",
            "More workers on a stuck handler can increase the failure rate.",
            "Queue depth stops growing and lag falls.",
        ),
        "timestamp_conflict": (
            "Compare the collector clocks for the two sources that share the cited identifier. Do not rewrite either timestamp.",
            "Changing application timeouts does not fix a clock offset.",
            "One source's clock is offset by about the cited gap, or the identifier was reused by two different events.",
        ),
        "replication_lag": (
            "Compare the primary and the cited replica's replay position at the same moment before changing the application.",
            "Promoting a lagging replica can lose the rows it has not replayed.",
            "Reads stop returning stale rows when the cited lag falls.",
        ),
        "data_exfiltration": (
            "Compare the cited destination and byte volume with this service's normal egress before blocking it.",
            "Blocking a destination that is a known backup will break that backup.",
            "The owner recognizes the destination, or the transfer stops after it is blocked.",
        ),
    }
    if category == "missing_index":
        target = (leading.get("details") or {}).get("index_target") or "the cited table and columns"
        specific["missing_index"] = (
            f"Review an index for {target}. Use only the cited plan and index metadata. Do not add an index that those rows do not name.",
            "A new index can slow writes. Review it on a replica or a quiet window.",
            "EXPLAIN for the cited statement stops scanning those filter columns.",
        )
    details = leading.get("details") or {}
    tests = [item for item in details.get("tests") or [] if item]
    confirm = [item for item in details.get("confirm_if") or [] if item]
    action, risk, check = specific.get(
        category,
        (
            tests[0] if tests else "Collect the missing evidence named on the leading hypothesis before changing production.",
            "A change without the cited check can hide the wrong fault.",
            confirm[0] if confirm else "The new evidence confirms or rejects the leading hypothesis.",
        ),
    )
    return [
        {
            "priority": "immediate",
            "description": action,
            "rationale": leading["confidence_reason"],
            "expected_outcome": "The incident stops getting worse while the cause is checked.",
            "risk": risk,
            "dependencies": "Access to the cited service and a human approval.",
            "approval": "required",
            "complexity": "medium",
            "rollback": "Revert the specific change. No production change has been executed.",
            "verification": check,
            "executed": False,
            "executable": False,
        },
        {
            "priority": "corrective",
            "description": f"Fix the underlying {category.replace('_', ' ')} only after the confirming test on the hypothesis passes.",
            "rationale": "A corrective change before confirmation can target the wrong layer.",
            "expected_outcome": "The cited failure mode stops recurring.",
            "risk": "The corrective change can have its own regressions.",
            "dependencies": "The confirming evidence listed on the hypothesis.",
            "approval": "required",
            "complexity": "high",
            "rollback": "Ship the previous known configuration or revision for that service.",
            "verification": leading["details"]["confirm_if"][0] if leading["details"]["confirm_if"] else check,
            "executed": False,
            "executable": False,
        },
        {
            "priority": "preventive",
            "description": "Alert on the cited signal, with the same definition used in this evidence, so the next occurrence is visible before users are.",
            "rationale": "The investigation needed this evidence. The alert should use that definition.",
            "expected_outcome": "The same condition pages on the signal instead of on user reports.",
            "risk": "A noisy threshold will train people to ignore it.",
            "dependencies": "Agreement on the metric definition.",
            "approval": "required",
            "complexity": "low",
            "rollback": "Remove the new alert rule.",
            "verification": "A replay of the cited numbers would have crossed the alert.",
            "executed": False,
            "executable": False,
        },
    ]


def _claim_support(classification: str, calculation: dict | None) -> str:
    if calculation:
        return "calculated"
    if classification == "observed":
        return "observed"
    if classification in {"inference", "derived"}:
        return "inferred"
    return "unconfirmed"


def _sources(ids: list[str], by_id: dict) -> list[dict]:
    sources = []
    for evidence_id in ids:
        item = by_id.get(evidence_id) or {}
        attrs = item.get("attributes") or {}
        sources.append(
            {
                "evidence_id": evidence_id,
                "filename": attrs.get("filename") or "",
                "location": item.get("source_ref") or (f"line {attrs['line']}" if attrs.get("line") else ""),
            }
        )
    return sources


def _anchors(ids: list[str], by_id: dict) -> list[dict]:
    anchors = []
    for evidence_id in ids:
        item = by_id.get(evidence_id) or {}
        span = snippet(str(item.get("content") or ""))
        if span:
            anchors.append({"evidence_id": evidence_id, "span": span})
    return anchors


def _material_claims(
    leading: dict,
    items: list[dict] | None,
    *,
    timeline: list[dict],
    chain: list[dict],
    recovery: dict,
    recommendations: list[dict],
    conflicts: list[dict],
    calculations: dict,
    signals: list[dict],
) -> list[dict]:
    """Material claims only. Narration is not split into one claim per sentence."""

    by_id = {item.get("id"): item for item in items or [] if item.get("id")}
    recorded = {str(evidence_id) for conflict in conflicts or [] for evidence_id in conflict.get("evidence_ids") or []}
    claims: list[dict] = []

    def add(claim: dict) -> None:
        claim["claim_id"] = f"cl-{len(claims) + 1}"
        claims.append(claim)

    classification = leading["details"]["classification"]
    if classification not in {"observed", "derived", "inference", "hypothesis", "missing"}:
        classification = "inference"
    calculation = leading["details"].get("calculation")
    if calculation:
        classification = "derived"
    support = _claim_support(classification, calculation if isinstance(calculation, dict) else None)
    kind = "security" if leading.get("category") in {"authentication_anomaly", "suspicious_api_key", "credential_exposure"} else "root_cause"
    if kind == "security" and support == "observed":
        support = "inferred"
        classification = "inference"
    ids = [evidence_id for evidence_id in leading.get("supporting") or [] if evidence_id in by_id]
    if ids:
        rows = [by_id[evidence_id] for evidence_id in ids]
        root: dict[str, Any] = {
            "claim_type": kind,
            "text": cite(leading["description"], rows),
            "evidence_ids": ids,
            "contradicting_ids": [str(item) for item in leading.get("contradicting") or [] if str(item) in recorded],
            "support": support,
            "classification": classification,
            "sources": _sources(ids, by_id),
            "anchors": _anchors(ids, by_id),
            "finding_id": leading["details"].get("hypothesis_id") or f"h-{leading.get('category')}",
            "verification_status": leading["details"].get("verification_status") or "",
            "evidence_type": leading["details"].get("evidence_type") or "",
            "supporting_quotes": leading["details"].get("supporting_quotes") or [],
            "missing_evidence": list(leading.get("missing") or []),
            "recommended_next_steps": leading["details"].get("recommended_next_steps") or [],
            "confidence": leading.get("confidence") or "",
            "causal_relationship": leading["details"].get("relation") or "",
        }
        if isinstance(calculation, dict):
            root["calculation"] = calculation
        add(root)

    by_kind: dict[str, list[dict]] = {}
    for signal in signals or []:
        by_kind.setdefault(str(signal.get("kind") or ""), []).append(signal)
    if by_kind.get("checkout") and by_kind.get("checkin") and not any(
        is_measured_query(str(signal.get("detail") or "")) for signal in by_kind.get("slow_query") or []
    ):
        retained: list[str] = []
        for kind in ("checkout", "checkin", "graph_execution"):
            for signal in by_kind.get(kind) or []:
                evidence_id = str(signal.get("evidence_id") or "")
                if evidence_id in by_id and evidence_id not in retained:
                    retained.append(evidence_id)
        if retained:
            rows = [by_id[evidence_id] for evidence_id in retained]
            sentence = "A connection was checked out and later returned to the pool."
            if by_kind.get("graph_execution"):
                sentence += " It stayed checked out while graph execution was recorded."
            sentence += (
                " No SQL statement or query execution duration was measured for that interval."
                " Holding a connection is not a measured query."
            )
            add(
                {
                    "claim_type": "observation",
                    "text": cite(sentence, rows),
                    "evidence_ids": retained,
                    "contradicting_ids": [],
                    "support": "observed",
                    "classification": "observed",
                    "verification_status": "verified",
                    "evidence_type": "direct",
                    "finding_id": "cl-connection-retention",
                    "sources": _sources(retained, by_id),
                    "anchors": _anchors(retained, by_id),
                    "supporting_quotes": [snippet(str(row.get("content") or "")) for row in rows if snippet(str(row.get("content") or ""))],
                    "missing_evidence": ["A SQL statement or database span with a measured execution duration."],
                    "recommended_next_steps": [
                        "Collect the statement text and its execution duration before calling this a slow query."
                    ],
                    "confidence": "high",
                    "causal_relationship": "observed_failure",
                }
            )

    if timeline:
        chosen: list[str] = []
        for event in (timeline[0], timeline[-1]):
            evidence_id = str(event.get("evidence_id") or "")
            if evidence_id in by_id and evidence_id not in chosen:
                chosen.append(evidence_id)
        if chosen:
            unknown = any(not event.get("timezone_known") for event in timeline)
            if unknown:
                rows = [by_id[evidence_id] for evidence_id in chosen]
                cited_ids = chosen
                text = cite("A timeline timestamp has timezone unknown and stays unknown.", rows)
                timeline_support = "unconfirmed"
                timeline_class = "hypothesis"
            else:
                cited_ids = [chosen[0]]
                rows = [by_id[chosen[0]]]
                text = cite(f"Timeline: {timeline[0]['summary']}", rows)
                timeline_support = "observed"
                timeline_class = "observed"
            add(
                {
                    "claim_type": "timeline",
                    "text": text,
                    "evidence_ids": cited_ids,
                    "contradicting_ids": [],
                    "support": timeline_support,
                    "classification": timeline_class,
                    "sources": _sources(cited_ids, by_id),
                    "anchors": _anchors(cited_ids, by_id),
                }
            )

    for edge in chain or []:
        edge_ids = [evidence_id for evidence_id in edge.get("evidence_ids") or [] if evidence_id in by_id]
        if len(edge_ids) < 2 or edge.get("established") is True:
            continue
        rows = [by_id[evidence_id] for evidence_id in edge_ids]
        statement = str(edge.get("limit") or "An inferred relationship. It is not established from time order alone.")
        add(
            {
                "claim_type": "causal",
                "text": cite(statement, rows),
                "evidence_ids": edge_ids,
                "contradicting_ids": [],
                "support": "inferred",
                "classification": "inference",
                "sources": _sources(edge_ids, by_id),
                "anchors": _anchors(edge_ids, by_id),
            }
        )

    pool = calculations.get("pool_capacity") if isinstance(calculations, dict) else None
    if isinstance(pool, dict) and pool.get("potential") is not None:
        config_ids: list[str] = []
        for signal in signals or []:
            evidence_id = str(signal.get("evidence_id") or "")
            if signal.get("kind") == "pool_config" and evidence_id in by_id and evidence_id not in config_ids:
                config_ids.append(evidence_id)
        if config_ids:
            rows = [by_id[evidence_id] for evidence_id in config_ids]
            statement = (
                f"Configured capacity is {pool.get('potential')}. "
                f"The database maximum is {pool.get('database_max')}. "
                f"{pool.get('expression') or ''} {pool.get('potential')} is configured capacity, not a measurement."
            )
            add(
                {
                    "claim_type": "calculation",
                    "text": cite(statement, rows),
                    "evidence_ids": config_ids,
                    "contradicting_ids": [],
                    "support": "calculated",
                    "classification": "derived",
                    "calculation": pool,
                    "sources": _sources(config_ids, by_id),
                    "anchors": _anchors(config_ids, by_id),
                }
            )

    recovered = [signal for signal in signals or [] if signal.get("kind") == "recovered" and signal.get("evidence_id") in by_id]
    if recovered:
        evidence_id = recovered[0]["evidence_id"]
        rows = [by_id[evidence_id]]
        if recovery.get("complete") is True:
            statement = "A recovery line was cited and no later failure was stored."
        elif recovery.get("recurring"):
            statement = "A recovery line was cited and a later failure was stored. Recovery is not complete."
        else:
            statement = "A recovery line was cited. It is not treated as full restoration."
        add(
            {
                "claim_type": "recovery",
                "text": cite(statement, rows),
                "evidence_ids": [evidence_id],
                "contradicting_ids": [],
                "support": "observed",
                "classification": "observed",
                "sources": _sources([evidence_id], by_id),
                "anchors": _anchors([evidence_id], by_id),
            }
        )

    if recommendations and ids:
        evidence_id = ids[0]
        statement = recommendations[0]["description"] + " This recommendation is not an observed fact."
        add(
            {
                "claim_type": "recommendation",
                "text": cite(statement, [by_id[evidence_id]]),
                "evidence_ids": [evidence_id],
                "contradicting_ids": [],
                "support": "unconfirmed",
                "classification": "hypothesis",
                "sources": _sources([evidence_id], by_id),
                "anchors": _anchors([evidence_id], by_id),
            }
        )
    return claims


def _omissions(evidence: list[dict]) -> list[dict]:
    found = []
    for item in evidence:
        attrs = item.get("attributes") or {}
        if attrs.get("role") != "parent":
            continue
        if not attrs.get("omitted_events") and not attrs.get("truncated"):
            continue
        found.append(
            {
                "evidence_id": item.get("id"),
                "filename": attrs.get("filename") or "",
                "lines_seen": attrs.get("lines_seen"),
                "stored_events": attrs.get("stored_events"),
                "omitted_events": attrs.get("omitted_events"),
                "omit_reasons": attrs.get("omit_reasons") or [],
            }
        )
    return found


def _sections(**kwargs: Any) -> dict[str, str]:
    hypotheses: list[dict] = kwargs["hypotheses"]
    leading = hypotheses[0]
    timeline = kwargs["timeline"]
    requests = kwargs["requests"]
    recommendations = kwargs["recommendations"]
    understanding = kwargs["understanding"]
    decision = kwargs["decision"]
    title = kwargs["title"]
    lines = []
    for event in timeline[:12]:
        lines.append(f"{event['timestamp']} — {event['summary']} ({event['evidence_id']})")
    conflict_text = " ".join(item["summary"] for item in kwargs["conflicts"])
    verified = [
        item["description"]
        for item in hypotheses
        if (item.get("details") or {}).get("verification_status") == "verified"
    ]
    confirmed = " ".join(verified) if verified else "Nothing is confirmed yet."
    hypothesis_lines = [
        f"H{item['rank']} {item['category']} ({item['confidence']}): {item['description']}" for item in hypotheses
    ]
    immediate = next((item["description"] for item in recommendations if item["priority"] == "immediate"), "")
    long_term = next((item["description"] for item in recommendations if item["priority"] == "preventive"), "")
    risks = "; ".join(item["risk"] for item in recommendations)
    sections = {
        "overview": f"{title}. {leading['description']}",
        "severity_and_impact": understanding.get("impact") or "Impact is limited to what the incident text and the cited evidence state.",
        "affected_services": ", ".join(understanding.get("services") or []) or "No service field was set on the evidence.",
        "executive_summary": (
            f"The leading hypothesis is {leading['category'].replace('_', ' ')} "
            f"with {leading['confidence']} evidence strength. Decision: {decision}. "
            "Evidence strength is not a probability."
        ),
        "timeline": "\n".join(lines) or "No event timestamps were present. Upload time was not used to fill the timeline.",
        "evidence_analyzed": f"{len(kwargs['evidence'])} evidence records were scored. Injection text was excluded from causes.",
        "confirmed_findings": confirmed,
        "root_cause_hypotheses": "\n".join(hypothesis_lines),
        "most_likely_root_cause": f"{leading['category']}: {leading['description']}",
        "supporting_evidence": ", ".join(leading["supporting"]) or "none",
        "contradicting_evidence": (", ".join(leading["contradicting"]) or "none") + (f" {conflict_text}" if conflict_text else ""),
        "confidence_assessment": f"{leading['confidence']}. {leading['confidence_reason']}",
        "missing_evidence": "\n".join(
            [item["artifact"] for item in requests]
            + [
                f"{hypothesis['category']}: {gap}"
                for hypothesis in hypotheses
                for gap in (hypothesis.get("missing") or [])
                if (hypothesis.get("details") or {}).get("verification_status") != "verified"
            ]
        )
        or "No extra artifact was required for the leading hypothesis.",
        "immediate_remediation": immediate,
        "long_term_corrective_actions": long_term,
        "operational_risks": risks,
        "recovery_verification": "Recovery was not checked. No action was executed.",
        "lessons_learned": leading["details"]["tests"][0] if leading["details"]["tests"] else "Keep the cited evidence with the incident.",
        "hypothesis_challenge": " ".join(
            f"{item['question']} {item['answer']}" for item in (kwargs.get("challenge") or {}).get("answers") or []
        ) or "The challenge stage did not run.",
        "timestamp_limitations": " ".join(item.get("summary") or "" for item in kwargs.get("timestamp_notes") or [])
        or "No timezone or clock-skew conflict was found. Timestamps without a zone were left off the timeline.",
        "duplicate_clusters": (
            f"{sum(1 for item in kwargs.get('relations') or [] if item.get('duplicate_of'))} duplicate link(s). "
            "A duplicate is not an independent observation."
        ),
        "omission_counts": " ".join(
            (
                f"{item.get('filename')}: examined {item.get('lines_seen')}, stored {item.get('stored_events')}, "
                f"omitted {item.get('omitted_events')} ({', '.join(item.get('omit_reasons') or []) or 'none'})."
            )
            for item in kwargs.get("omissions") or []
        ) or "No file reported omitted lines.",
    }
    return {key: scrub(sections[key]) for key in SECTION_KEYS}


def augment_plan(plan: list[str], evidence: list[dict]) -> list[str]:
    """Add specialists when the evidence content needs them. A written account alone is unchanged."""

    kinds = {str(item.get("source_type") or "") for item in evidence}
    file_kinds = kinds - {"report", "history"}
    if not file_kinds:
        return plan
    blob = " ".join((item.get("content") or "") for item in evidence if item.get("source_type") != "report").lower()
    extra: list[str] = []
    if re.search(r"connection|postgres|deadlock|slow query|pool_size|max_connections|idle", blob):
        extra.append("database_analyst")
    if re.search(r"oom|crashloop|disk|no space|replica|unreachable|no route|memory_mb|certificate|iowait|io_wait|dns lookup|name resolution", blob):
        extra.append("infrastructure_analyst")
    if re.search(r"unauthorized|api key|failed login|privilege|granted admin", blob):
        extra.append("security_analyst")
    if "deployment" in kinds or "diff --git" in blob:
        extra.append("deployment_investigator")
    merged = list(plan)
    for name in extra:
        if name not in merged:
            merged.append(name)
    return merged
