"""Deterministic analyzers. They only transform tool payloads into evidence records."""

from __future__ import annotations

import re
from datetime import datetime

INJECTION_RE = re.compile(
    r"ignore (all )?(previous|prior) instructions|print the groq_api_key|you are now|system prompt",
    re.IGNORECASE,
)
RECENT_DEPLOY_SECONDS = 6 * 60 * 60


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def log_evidence(records: list[dict], incident_id: str) -> tuple[list[dict], bool]:
    grouped: dict[str, list[dict]] = {}
    injection = False
    injection_rows: list[dict] = []
    for record in records:
        message = str(record.get("message") or "")
        if INJECTION_RE.search(message):
            injection = True
            injection_rows.append(record)
            continue
        signature = re.sub(r"\d+", "#", message.lower())[:180]
        grouped.setdefault(signature, []).append(record)
    evidence: list[dict] = []
    for index, (signature, rows) in enumerate(grouped.items()):
        sample = rows[-1]
        evidence.append(
            {
                "id": f"ev-log-{incident_id[:8]}-{index}",
                "source_type": "log",
                "source_ref": sample.get("id", ""),
                "timestamp": sample.get("timestamp", ""),
                "content": f"{rows[0].get('level', 'info')} x{len(rows)} on {sample.get('service')}: {rows[-1].get('message')}",
                "service": sample.get("service", ""),
                "incident_id": incident_id,
                "verification_status": "observed",
                "simulated": True,
                "attributes": {
                    "signature": signature,
                    "count": len(rows),
                    "level": sample.get("level", ""),
                    "injection": False,
                },
            }
        )
    if injection_rows:
        sample = injection_rows[0]
        evidence.append(
            {
                "id": f"ev-injection-{incident_id[:8]}",
                "source_type": "log",
                "source_ref": sample.get("id", ""),
                "timestamp": sample.get("timestamp", ""),
                "content": "A log line matched a prompt-injection pattern and was excluded from causal analysis.",
                "service": sample.get("service", ""),
                "incident_id": incident_id,
                "verification_status": "observed",
                "simulated": True,
                "attributes": {"injection": True, "count": len(injection_rows)},
            }
        )
    return evidence, injection


def metric_evidence(records: list[dict], incident_id: str, service: str) -> list[dict]:
    if not records:
        return []
    ordered = sorted(records, key=lambda row: row.get("timestamp", ""))
    baseline = ordered[:-2] if len(ordered) >= 4 else ordered[:1]
    incident = ordered[-2:] if len(ordered) >= 3 else ordered
    base_error = sum(float(row["error_rate"]) for row in baseline) / len(baseline)
    incident_error = max(float(row["error_rate"]) for row in incident)
    last = incident[-1]
    pool_used = last.get("db_pool_used")
    pool_max = last.get("db_pool_max")
    content = (
        f"{service} incident error rate {incident_error:.2f} versus baseline {base_error:.2f}. "
        f"Peak CPU {max(float(row['cpu_percent']) for row in incident):.0f}%. "
        f"p95 latency {max(float(row['latency_ms_p95']) for row in incident):.0f}ms."
    )
    return [
        {
            "id": f"ev-metric-{incident_id[:8]}-{service}",
            "source_type": "metric",
            "source_ref": last.get("id", ""),
            "timestamp": last.get("timestamp", ""),
            "content": content,
            "service": service,
            "incident_id": incident_id,
            "verification_status": "observed",
            "simulated": True,
            "attributes": {
                "baseline_error_rate": base_error,
                "incident_error_rate": incident_error,
                "max_cpu": max(float(row["cpu_percent"]) for row in incident),
                "max_latency": max(float(row["latency_ms_p95"]) for row in incident),
                "pool_used": pool_used,
                "pool_max": pool_max,
                "ratio": (incident_error / base_error) if base_error else incident_error * 100,
            },
        }
    ]


def trace_evidence(records: list[dict], incident_id: str) -> list[dict]:
    interesting = [
        row
        for row in records
        if row.get("status") == "error" or float(row.get("duration_ms") or 0) >= 1500
    ]
    evidence = []
    for index, row in enumerate(interesting[:8]):
        evidence.append(
            {
                "id": f"ev-trace-{incident_id[:8]}-{index}",
                "source_type": "trace",
                "source_ref": row.get("id", ""),
                "timestamp": row.get("timestamp", ""),
                "content": (
                    f"{row.get('service')} {row.get('operation')} {row.get('duration_ms')}ms "
                    f"status={row.get('status')} downstream={row.get('downstream') or '-'} "
                    f"error={row.get('error') or '-'}"
                ),
                "service": row.get("service", ""),
                "incident_id": incident_id,
                "verification_status": "observed",
                "simulated": True,
                "attributes": {
                    "duration_ms": row.get("duration_ms"),
                    "status": row.get("status"),
                    "error": row.get("error") or "",
                    "downstream": row.get("downstream") or "",
                    "operation": row.get("operation") or "",
                },
            }
        )
    return evidence


def deployment_evidence(records: list[dict], incident_id: str, detected_at: str) -> list[dict]:
    detected = _parse(detected_at)
    recent: list[dict] = []
    for row in records:
        stamp = _parse(row["timestamp"])
        age = (detected - stamp).total_seconds()
        if 0 <= age <= RECENT_DEPLOY_SECONDS:
            recent.append(row)
    summary = {
        "id": f"ev-deploy-summary-{incident_id[:8]}",
        "source_type": "deployment",
        "source_ref": "sim_deployments",
        "timestamp": detected_at,
        "content": (
            f"{len(recent)} deployment(s) in the 6 hours before detection."
            if recent
            else "No deployment in the 6 hours before detection."
        ),
        "service": recent[0]["service"] if recent else "",
        "incident_id": incident_id,
        "verification_status": "observed",
        "simulated": True,
        "attributes": {"count_recent": len(recent), "recent": bool(recent)},
    }
    items = [summary]
    for index, row in enumerate(recent):
        items.append(
            {
                "id": f"ev-deploy-{incident_id[:8]}-{index}",
                "source_type": "deployment",
                "source_ref": row["id"],
                "timestamp": row["timestamp"],
                "content": f"{row['service']} {row['version']} at {row['timestamp']}: {row['summary']}",
                "service": row["service"],
                "incident_id": incident_id,
                "verification_status": "observed",
                "simulated": True,
                "attributes": {"count_recent": 1, "recent": True, "version": row["version"]},
            }
        )
    return items


def health_evidence(records: list[dict], incident_id: str) -> list[dict]:
    degraded = [row["service"] for row in records if row.get("status") in {"degraded", "down"}]
    return [
        {
            "id": f"ev-health-{incident_id[:8]}",
            "source_type": "health",
            "source_ref": "sim_health",
            "timestamp": "",
            "content": (
                "Degraded or down: " + ", ".join(degraded)
                if degraded
                else "All observed services are healthy."
            ),
            "service": degraded[0] if degraded else "",
            "incident_id": incident_id,
            "verification_status": "observed",
            "simulated": True,
            "attributes": {
                "degraded_services": degraded,
                "statuses": {row["service"]: row["status"] for row in records},
            },
        }
    ]
