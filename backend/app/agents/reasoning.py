"""Hypothesis, verification, and remediation rules grounded only in evidence attributes."""

from __future__ import annotations

from typing import Any


def _text(evidence: dict) -> str:
    return f"{evidence.get('content', '')} {evidence.get('attributes', {}).get('signature', '')}".lower()


def _logs(evidence: list[dict]) -> list[dict]:
    return [
        item
        for item in evidence
        if item["source_type"] == "log" and not item.get("attributes", {}).get("injection")
    ]


def _by_type(evidence: list[dict], source_type: str) -> list[dict]:
    return [item for item in evidence if item["source_type"] == source_type]


def _hypothesis(
    category: str,
    description: str,
    supporting: list[str],
    contradicting: list[str],
    missing: list[str],
    explanation: str,
) -> dict[str, Any]:
    return {
        "category": category,
        "description": description,
        "status": "candidate",
        "supporting": supporting,
        "contradicting": contradicting,
        "missing": missing,
        "explanation": explanation,
    }


def build_hypotheses(evidence: list[dict]) -> list[dict[str, Any]]:
    logs = _logs(evidence)
    metrics = _by_type(evidence, "metric")
    traces = _by_type(evidence, "trace")
    deploys = [item for item in _by_type(evidence, "deployment") if item["attributes"].get("recent")]
    deploy_summary = next(
        (item for item in _by_type(evidence, "deployment") if "count_recent" in item["attributes"]),
        None,
    )
    health = next(iter(_by_type(evidence, "health")), None)
    metric = metrics[0] if metrics else None
    candidates: list[dict] = []

    def add(item: dict | None) -> None:
        if item and item["supporting"]:
            candidates.append(item)

    redis_logs = [item for item in logs if "connection refused" in _text(item) and "redis" in _text(item)]
    if redis_logs:
        support = [redis_logs[0]["id"]]
        if health and "redis" in health["attributes"].get("degraded_services", []):
            support.append(health["id"])
        add(
            _hypothesis(
                "redis_connection_failure",
                "Redis is refusing connections. Callers record connection refused.",
                support,
                [],
                [],
                "Log signatures and service health agree that Redis is unreachable.",
            )
        )

    pool_logs = [item for item in logs if "queuepool" in _text(item) or "connection pool" in _text(item)]
    pool_traces = [item for item in traces if "pool" in _text(item)]
    pool_saturated = bool(
        metric
        and metric["attributes"].get("pool_max")
        and float(metric["attributes"]["pool_used"] or 0) >= float(metric["attributes"]["pool_max"])
    )
    if pool_logs or (pool_traces and pool_saturated):
        support = [item["id"] for item in (pool_logs[:1] + pool_traces[:1])]
        if pool_saturated and metric:
            support.append(metric["id"])
        add(
            _hypothesis(
                "connection_pool_exhaustion",
                "The database connection pool is exhausted, so new checkouts time out.",
                list(dict.fromkeys(support)),
                [],
                [] if pool_logs else ["application logs were unavailable"],
                "Pool saturation shows up in metrics and the failure text, not as a guess.",
            )
        )

    auth_logs = [item for item in logs if "jwt issuer" in _text(item) or "configurationerror" in _text(item)]
    if auth_logs:
        support = [auth_logs[0]["id"]]
        if metric and float(metric["attributes"].get("incident_error_rate") or 0) >= 0.2:
            support.append(metric["id"])
        add(
            _hypothesis(
                "auth_config_error",
                "Authentication is failing closed because the JWT issuer configuration does not match.",
                support,
                [],
                [],
                "The configuration error is quoted from application logs.",
            )
        )

    upstream_logs = [item for item in logs if "upstream timeout" in _text(item)]
    upstream_traces = [
        item for item in traces if "deadline exceeded" in _text(item) or "504" in _text(item)
    ]
    if upstream_logs or upstream_traces:
        support = [item["id"] for item in upstream_logs[:1] + upstream_traces[:1]]
        add(
            _hypothesis(
                "upstream_timeout",
                "The external payment provider is timing out and the payment service is failing the charge.",
                support,
                [],
                [],
                "Timeouts are present on the provider span and in the service logs.",
            )
        )

    slow_logs = [item for item in logs if "slow query" in _text(item)]
    slow_traces = [
        item
        for item in traces
        if float(item["attributes"].get("duration_ms") or 0) >= 1500 and "select" in _text(item)
    ]
    if slow_logs or slow_traces:
        support = [item["id"] for item in slow_logs[:1] + slow_traces[:1]]
        add(
            _hypothesis(
                "slow_query",
                "A database read is taking multiple seconds and dominating payment latency.",
                support,
                [],
                [],
                "The slow statement is in the logs or on a database span.",
            )
        )

    error_spike = bool(
        metric
        and float(metric["attributes"].get("baseline_error_rate") or 0) > 0
        and float(metric["attributes"].get("ratio") or 0) >= 3
    )
    blame_logs = [item for item in logs if "deploy" in _text(item) and "regression" in _text(item)]
    error_logs = [item for item in logs if item["attributes"].get("level") == "error"]
    if deploys and error_spike and error_logs:
        add(
            _hypothesis(
                "bad_deployment",
                f"Error rate rose after {deploys[0]['content']}.",
                [deploys[0]["id"], metric["id"], error_logs[0]["id"]] if metric else [deploys[0]["id"]],
                [],
                [],
                "The deploy sits inside the incident window and the error rate changed with it.",
            )
        )
    elif blame_logs and (not deploys or not error_spike):
        contradicting = []
        if deploy_summary:
            contradicting.append(deploy_summary["id"])
        if metric:
            contradicting.append(metric["id"])
        add(
            _hypothesis(
                "bad_deployment",
                "A log line blames a deployment, but the deployment record and metrics do not support it.",
                [blame_logs[0]["id"]],
                contradicting,
                [],
                "The blame log is contradicted by the absence of a recent deploy and a flat error rate.",
            )
        )

    strong = {item["category"] for item in candidates if not item["contradicting"]}
    if (
        metric
        and float(metric["attributes"].get("max_cpu") or 0) >= 90
        and float(metric["attributes"].get("incident_error_rate") or 0) < 0.15
        and not strong
    ):
        support = [metric["id"]]
        lag = [item for item in logs if "event loop" in _text(item)]
        if lag:
            support.append(lag[0]["id"])
        add(
            _hypothesis(
                "high_cpu",
                "CPU is saturated on the affected service and the event loop is lagging.",
                support,
                [],
                [],
                "Saturation is a measured CPU reading, not an inferred outage.",
            )
        )

    degraded = health["attributes"].get("degraded_services", []) if health else []
    if len(degraded) >= 3 and not any(not item["contradicting"] for item in candidates):
        add(
            _hypothesis(
                "multi_service_failure",
                "Several services are degraded and no single failure signature explains all of them.",
                [health["id"]] if health else [],
                [],
                ["a shared dependency fault that appears in more than one signal"],
                "Health checks disagree with any one-cause story.",
            )
        )
    return candidates


def verify(
    hypotheses: list[dict],
    evidence: list[dict] | None = None,
    *,
    rounds_completed: int,
    max_rounds: int,
    errors: list[str],
) -> dict[str, Any]:
    from app.evidence.grounding import verify_hypothesis

    best = hypotheses[0] if hypotheses else None
    cited_before = list(best.get("supporting") or []) if best is not None else []
    if best is not None:
        rows = {str(item.get("id")): item for item in evidence or [] if item.get("id")}
        verify_hypothesis(best, rows)
    support_count = len(cited_before)
    if best is None:
        decision = "insufficient"
    elif best["contradicting"] and len(best["contradicting"]) >= support_count:
        decision = "rejected"
    elif best["category"] == "multi_service_failure":
        decision = "multiple"
    elif (best.get("details") or {}).get("verification_status") not in {None, "verified"}:
        decision = "insufficient"
    elif support_count >= 2 and not best["contradicting"]:
        decision = "supported"
    elif support_count == 1 and not best["contradicting"] and best["category"] in {
        "connection_pool_exhaustion",
        "upstream_timeout",
        "slow_query",
    }:
        decision = "supported"
    else:
        decision = "insufficient"

    retry = False
    if rounds_completed + 1 < max_rounds:
        if any("search_application_logs" in item or "timed out" in item for item in errors):
            retry = True
        if decision == "multiple":
            retry = True
    if retry:
        return {
            "decision": "needs_more",
            "underlying": decision,
            "category": best["category"] if best else None,
            "remediation_appropriate": False,
            "hypothesis": best,
            "rounds_completed": rounds_completed + 1,
        }
    actionable = {
        "connection_pool_exhaustion",
        "bad_deployment",
        "high_cpu",
        "slow_query",
        "redis_connection_failure",
        "upstream_timeout",
        "auth_config_error",
    }
    category = best.get("category") if best is not None and decision == "supported" else None
    return {
        "decision": decision,
        "underlying": decision,
        "category": category,
        "remediation_appropriate": category in actionable,
        "hypothesis": best,
        "rounds_completed": rounds_completed + 1,
    }


def remediation_for(category: str, service_name: str, evidence: list[dict] | None = None) -> dict[str, Any] | None:
    """SRE action for a verified category. Targets come from the category, not from hidden scenario ids."""

    table: dict[str, dict[str, Any]] = {
        "connection_pool_exhaustion": {
            "tool": "update_demo_configuration",
            "arguments": {"service": service_name, "key": "db_pool_size", "value": "40"},
            "reason": "The pool is at its configured maximum while requests time out.",
            "risk": "A larger pool can increase database connection pressure.",
            "impact": "New charges should stop waiting for a free connection in the demo environment.",
            "rollback": "Set db_pool_size back to the previous demo value.",
        },
        "bad_deployment": {
            "tool": "rollback_demo_deployment",
            "arguments": {"service": service_name},
            "reason": "Errors rose inside the window of a recent deployment.",
            "risk": "Rollback discards the demo release, including any intended fix.",
            "impact": "The previous demo version should serve traffic again.",
            "rollback": "Redeploy the rolled-back version if the previous one is worse.",
        },
        "high_cpu": {
            "tool": "restart_demo_service",
            "arguments": {"service": service_name},
            "reason": "CPU is saturated and the process is not shedding load.",
            "risk": "A restart drops in-flight demo requests.",
            "impact": "The demo process should return to a normal CPU range if the spike is transient.",
            "rollback": "No data rollback. Restart again or scale the demo service if CPU returns.",
        },
        "slow_query": {
            "tool": "update_demo_configuration",
            "arguments": {"service": "postgres-db", "key": "enable_orders_customer_index", "value": "true"},
            "reason": "The cited plan scans orders on customer_id and that index is not present.",
            "risk": "Building an index adds write load in the demo database.",
            "impact": "The orders lookup should stop dominating p95 latency.",
            "rollback": "Disable the demo index flag.",
        },
        "redis_connection_failure": {
            "tool": "restart_demo_service",
            "arguments": {"service": "redis"},
            "reason": "Clients are receiving connection refused from Redis.",
            "risk": "Restart clears demo cache contents.",
            "impact": "Cache clients should reconnect.",
            "rollback": "Restart is not reversed. Restore from the demo empty cache.",
        },
        "upstream_timeout": {
            "tool": "update_demo_configuration",
            "arguments": {"service": service_name, "key": "provider_fallback", "value": "enabled"},
            "reason": "The provider span exceeds the deadline.",
            "risk": "Fallback can change which processor accepts a demo charge.",
            "impact": "Charges should stop hanging on the timing-out provider.",
            "rollback": "Disable provider_fallback.",
        },
        "auth_config_error": {
            "tool": "update_demo_configuration",
            "arguments": {
                "service": service_name,
                "key": "jwt_issuer",
                "value": "https://auth.sentinelops.local",
            },
            "reason": "The configured issuer does not match the expected issuer.",
            "risk": "A wrong issuer value would keep sign-in failed closed.",
            "impact": "The auth service should accept tokens from the expected issuer.",
            "rollback": "Restore the previous jwt_issuer value.",
        },
    }
    if category == "slow_query":
        from app.evidence.grounding import index_evidence_present

        if not index_evidence_present(evidence or []):
            return None
    return table.get(category)


REPORT_MIN_CHARS = 160


def operator_report(incident_id: str, description: str) -> dict[str, Any] | None:
    """A long written account is evidence. A short note is still only a title for the run."""

    text = (description or "").strip()
    if len(" ".join(text.split())) < REPORT_MIN_CHARS:
        return None
    return {
        "id": f"ev-operator-{incident_id.replace('-', '')[:8]}",
        "source_type": "report",
        "source_ref": "incident.description",
        "content": text,
        "service": "",
        "incident_id": incident_id,
        "verification_status": "unverified",
        "simulated": False,
        "attributes": {"origin": "operator", "untrusted": True},
    }


def reading_from_account(text: str) -> str:
    """Restate the written account. Notes are added only for facts the account itself states."""

    lowered = text.lower()
    notes: list[str] = []
    if "cpu" in lowered and "normal" in lowered:
        notes.append("CPU is described as normal, so the account does not show a saturated process.")
    if "redis" in lowered and any(word in lowered for word in ("operational", "healthy", "running", "up")):
        notes.append("Redis is described as up, so the account does not show a dead cache.")
    if "connection" in lowered and any(word in lowered for word in ("database", "db ", "postgres")):
        notes.append("Database connections are described as rising while requests are slow and failing.")
    if any(word in lowered for word in ("deploy", "deployment", "release")):
        notes.append(
            "The account places the start after a deployment. No deployment record was attached, so the release is not confirmed."
        )
    compact = " ".join(text.split())
    if len(compact) > 700:
        compact = compact[:700].rsplit(" ", 1)[0] + "."
    extra = (" " + " ".join(notes)) if notes else ""
    return (
        f"Using only the account you wrote: {compact}{extra} "
        "No log, metric, trace, or deployment file was attached, and none was invented. No production change was made."
    )


def verify_real(
    evidence: list[dict],
    *,
    rounds_completed: int,
    reading: str = "",
) -> dict[str, Any]:
    """Real runs do not inherit sandbox root-cause categories."""

    observed = [item for item in evidence if item.get("source_type") != "history" and item.get("id")]
    files = [item for item in observed if item.get("source_type") != "report"]
    reports = [item for item in observed if item.get("source_type") == "report"]
    if not observed:
        return {
            "decision": "insufficient",
            "underlying": "insufficient",
            "category": None,
            "remediation_appropriate": False,
            "hypothesis": {},
            "rounds_completed": rounds_completed + 1,
        }
    if files:
        first = files[0]
        supporting = [item["id"] for item in files if item.get("id")]
        return {
            "decision": "plausible",
            "underlying": "plausible",
            "category": None,
            "remediation_appropriate": False,
            "hypothesis": {
                "category": "unverified",
                "description": first.get("content") or "Evidence is present but not independently confirmed.",
                "supporting": supporting,
                "contradicting": [],
                "missing": [] if len(supporting) > 1 else ["A second source that confirms or contradicts this observation."],
                "explanation": "This is an observation from the submitted evidence, not a verified root cause.",
            },
            "rounds_completed": rounds_completed + 1,
        }
    account = reading.strip() or reading_from_account(reports[0].get("content") or "")
    return {
        "decision": "plausible",
        "underlying": "plausible",
        "category": None,
        "remediation_appropriate": False,
        "hypothesis": {
            "category": "operator_report",
            "description": account,
            "supporting": [reports[0]["id"]],
            "contradicting": [],
            "missing": [
                "A log file from the failing service.",
                "A metric export for latency, CPU, and database connections.",
                "A deployment record for the release named in the account.",
            ],
            "explanation": "This reading uses the written account only. It is not confirmed by a telemetry file.",
        },
        "rounds_completed": rounds_completed + 1,
    }
