"""Failure chains built only from cited signals. Close timestamps are not a dependency."""

from __future__ import annotations

import re
from datetime import datetime


def _delta(left: dict | None, right: dict | None) -> float | None:
    if left is None or right is None:
        return None
    start = aware(str(left.get("timestamp") or ""))
    end = aware(str(right.get("timestamp") or ""))
    if start is None or end is None:
        return None
    return (end - start).total_seconds()


def _sort_time(signal: dict) -> datetime:
    parsed = aware(str(signal.get("timestamp") or ""))
    if parsed is None:
        return datetime.min
    return parsed


def aware(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def build_chain(signals: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return cited edges and any edges dropped because they would loop.

    Time order never marks an edge as established.
    """

    edges: list[dict] = []
    upstream = _earliest(signals, {"upstream_timeout"})
    pressure = _earliest(signals, {"too_many_connections", "pool_timeout", "queuepool_limit"})
    retry = _earliest(signals, {"retry"})
    retry_missing = ["Retry or worker-concurrency telemetry was not in the stored evidence."] if pressure and upstream and retry is None else []
    if upstream is not None and pressure is not None:
        gap = _delta(upstream, pressure)
    else:
        gap = None
    if upstream is not None and pressure is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "triggers",
                "upstream_timeout",
                "connection_pool_exhaustion",
                upstream,
                pressure,
                gap,
                "The dependency timeout precedes the connection refusals. The gap is temporal, not proof by itself.",
                missing=retry_missing,
                alternative="The connection pressure may be a separate failure that only happened later.",
            )
        )
    if upstream is not None and retry is not None:
        gap = _delta(upstream, retry)
    else:
        gap = None
    if upstream is not None and retry is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "pressures",
                "upstream_timeout",
                "retry_amplification",
                upstream,
                retry,
                gap,
                "The timeout precedes the retries. The retries are a later mechanism, not a second root cause.",
            )
        )
    if retry is not None and pressure is not None:
        gap = _delta(retry, pressure)
    else:
        gap = None
    if retry is not None and pressure is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "pressures",
                "retry_amplification",
                "connection_pool_exhaustion",
                retry,
                pressure,
                gap,
                "Retries or extra workers precede the connection refusals. They are a mechanism, not the user-visible error.",
            )
        )
    deploy = _earliest(signals, {"deploy"})
    error = _earliest(signals, {"error"})
    if deploy is not None and error is not None:
        gap = _delta(deploy, error)
    else:
        gap = None
    if deploy is not None and error is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "temporal",
                "bad_deployment",
                "error",
                deploy,
                error,
                gap,
                "The deploy record precedes an error. Timing alone does not make the deploy the cause.",
                alternative="The errors may have another source that the deploy did not introduce.",
            )
        )
    slow = _earliest(signals, {"slow_query"})
    queue = _earliest(signals, {"queue"})
    if upstream is not None and queue is not None:
        gap = _delta(upstream, queue)
    else:
        gap = None
    if upstream is not None and queue is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "triggers",
                "upstream_timeout",
                "queue_backlog",
                upstream,
                queue,
                gap,
                "The dependency timeout precedes the queue growth. The backlog is a later symptom, not a second root cause.",
                alternative="The queue may be slow for a reason that is not this timeout.",
            )
        )
    if slow is not None and queue is not None:
        gap = _delta(slow, queue)
    else:
        gap = None
    if slow is not None and queue is not None and gap is not None and gap > 0:
        edges.append(
            _edge(
                "triggers",
                "slow_query",
                "queue_backlog",
                slow,
                queue,
                gap,
                "A slow statement precedes the queue growth. The backlog is a later symptom.",
                alternative="The queue may be deep because consumers are missing, not because this statement is slow.",
            )
        )
    edges.extend(_call_edges(signals))
    return _without_cycles(edges)


def read_timeline(items: list[dict], signals: list[dict], chain: list[dict]) -> list[str]:
    """Interpret the ordered events. Unzoned rows stay off the chronology."""

    notes: list[str] = []
    zoned = [item for item in items if aware(str(item.get("timestamp") or (item.get("attributes") or {}).get("event_time") or ""))]
    unzoned = [
        item
        for item in items
        if (item.get("attributes") or {}).get("timestamp_original") and not (item.get("attributes") or {}).get("timezone_known")
    ]
    if unzoned:
        notes.append(
            f"{len(unzoned)} event(s) had no timezone and were left off the timeline. Their clocks were not rewritten."
        )
    if not zoned:
        notes.append("No timezone-aware event time was present, so no chronology was built.")
        return notes
    errors = [signal for signal in signals if signal["kind"] == "error" and aware(signal.get("timestamp") or "")]
    if errors:
        first = min(errors, key=_sort_time)
        notes.append(f"First confirmed failure at {first['timestamp']} in {first['evidence_id']}.")
    deploys = [signal for signal in signals if signal["kind"] == "deploy" and aware(signal.get("timestamp") or "")]
    if deploys:
        first = min(deploys, key=_sort_time)
        notes.append(f"Deployment marker at {first['timestamp']} in {first['evidence_id']}. This is a marker, not a cause.")
    pressure = [
        signal
        for signal in signals
        if signal["kind"] in {"too_many_connections", "pool_timeout", "queuepool_limit", "cpu", "disk_full"}
        and aware(signal.get("timestamp") or "")
    ]
    if pressure:
        first = min(pressure, key=_sort_time)
        notes.append(f"Resource pressure is first cited at {first['timestamp']} in {first['evidence_id']}.")
    for edge in chain:
        if edge["relation"] != "triggers" or edge.get("gap_seconds") is None:
            continue
        notes.append(
            f"{edge['to_category'].replace('_', ' ')} began about {int(edge['gap_seconds'])} seconds after "
            f"{edge['from_category'].replace('_', ' ')}. This is a temporal relationship, not automatically causation."
        )
    recovered = [signal for signal in signals if signal["kind"] == "recovered" and aware(signal.get("timestamp") or "")]
    if recovered:
        notes.append("A later line reports recovery. Recovery is not a cause.")
        first = min(recovered, key=_sort_time)
        start = aware(str(first.get("timestamp") or ""))
        later = [
            signal
            for signal in signals
            if signal["kind"] in {"error", "network", "redis_down", "dns_failure", "tcp_connect", "tls_expired", "oom"}
            and (moment := aware(str(signal.get("timestamp") or ""))) is not None
            and start is not None
            and moment > start
        ]
        if later:
            notes.append("An error is cited after the recovery line, so recovery was not complete.")
    failed_hosts = _hosts(signals, {"error", "network", "disk_full", "redis_down"})
    healthy_hosts = _hosts(signals, {"healthy"})
    only_healthy = healthy_hosts - failed_hosts
    if failed_hosts and only_healthy:
        notes.append(
            f"The cited failure names {', '.join(sorted(failed_hosts))}. "
            f"{', '.join(sorted(only_healthy))} did not show that failure, so the outage looks partial."
        )
    return notes


def quality_report(evidence: list[dict], relations: list[dict]) -> list[dict]:
    """Say why a file is limited. There is no numeric quality score."""

    duplicates = {item["evidence_id"] for item in relations if item.get("duplicate_of")}
    parents = [item for item in evidence if (item.get("attributes") or {}).get("role") == "parent"]
    subjects = parents or evidence
    reports = []
    for item in subjects:
        attrs = item.get("attributes") or {}
        filename = attrs.get("filename") or item.get("source_ref") or item.get("id")
        source_type = item.get("source_type") or ""
        kind = "derived configuration" if source_type in {"document", "deployment"} else "direct observation"
        if source_type in {"log", "trace", "metric"}:
            kind = "direct observation"
        child_ids = [
            other.get("id")
            for other in evidence
            if (other.get("attributes") or {}).get("filename") == attrs.get("filename") and other.get("id") != item.get("id")
        ]
        duplicate_count = len([evidence_id for evidence_id in child_ids if evidence_id in duplicates])
        reports.append(
            {
                "filename": filename,
                "parse_status": attrs.get("parse_status") or "ok",
                "kind": kind,
                "timezone_known": attrs.get("timezone_known"),
                "duplicate_rows": duplicate_count,
                "lines_seen": attrs.get("lines_seen"),
                "stored_events": attrs.get("stored_events"),
                "omitted_events": attrs.get("omitted_events") or 0,
                "omit_reasons": attrs.get("omit_reasons") or [],
                "limitation": _limit_text(attrs, duplicate_count, kind),
            }
        )
    return reports


def _limit_text(attrs: dict, duplicate_count: int, kind: str) -> str:
    parts = [f"The file is {kind}."]
    if attrs.get("parse_status") not in {None, "", "ok"}:
        parts.append(f"Parse status is {attrs.get('parse_status')}.")
    if attrs.get("timezone_known") is False:
        parts.append("At least one timestamp has no timezone.")
    if duplicate_count:
        parts.append(f"{duplicate_count} stored row(s) repeat another row and are not independent.")
    omitted = attrs.get("omitted_events") or 0
    if omitted:
        reasons = ", ".join(attrs.get("omit_reasons") or []) or "cap"
        parts.append(f"{omitted} line(s) were not stored ({reasons}).")
    if len(parts) == 1:
        parts.append("No truncation, duplicate, or timezone limit was recorded for this file.")
    return " ".join(parts)


def _earliest(signals: list[dict], kinds: set[str]) -> dict | None:
    rows = [signal for signal in signals if signal.get("kind") in kinds and aware(signal.get("timestamp") or "")]
    if not rows:
        return None
    return min(rows, key=_sort_time)


def _edge(
    relation: str,
    source: str,
    target: str,
    left: dict,
    right: dict,
    gap: float,
    limit: str,
    *,
    missing: list[str] | None = None,
    alternative: str = "",
    contradictions: list[str] | None = None,
) -> dict:
    shared = _same_correlation(left, right)
    return {
        "relation": relation,
        "from_category": source,
        "to_category": target,
        "from_id": left["evidence_id"],
        "to_id": right["evidence_id"],
        "evidence_ids": [left["evidence_id"], right["evidence_id"]],
        "gap_seconds": gap,
        "limit": limit,
        "basis": "observed" if shared else "inferred",
        "established": False,
        "contradictions": contradictions or [],
        "missing": missing or [],
        "alternative": alternative,
    }


def _same_correlation(left: dict, right: dict) -> bool:
    for key in ("trace_id", "request_id"):
        token = str(left.get(key) or "")
        if token and token == str(right.get(key) or ""):
            return True
    return False


def _call_edges(signals: list[dict]) -> list[dict]:
    """A timeout that names another stored service is a candidate, not a confirmed dependency."""

    calls = []
    for signal in signals:
        if signal.get("kind") != "upstream_timeout" or not aware(signal.get("timestamp") or ""):
            continue
        detail = signal.get("detail") or ""
        source = str(signal.get("service") or "")
        named = re.search(r"\bservice[:=]\s*([A-Za-z0-9._-]+)", detail)
        if not source and named:
            source = named.group(1)
        match = re.search(r"\bcalling\s+([A-Za-z0-9._-]+)", detail)
        if not source or not match or match.group(1) == source:
            continue
        calls.append((signal, source, match.group(1)))
    by_service = {source: signal for signal, source, _target in calls}
    edges = []
    for signal, source, target in calls:
        other = by_service.get(target)
        if other is None or other["evidence_id"] == signal["evidence_id"]:
            continue
        gap = _delta(signal, other)
        if gap is None:
            continue
        edges.append(
            _edge(
                "temporal",
                source,
                target,
                signal,
                other,
                gap,
                "One stored service reports a timeout calling another stored service. That names a direction. It does not prove the cause.",
                alternative="The services may be reporting the same symptom rather than a dependency.",
            )
        )
    return edges


def _without_cycles(edges: list[dict]) -> tuple[list[dict], list[dict]]:
    kept: list[dict] = []
    rejected: list[dict] = []
    adjacent: dict[str, set[str]] = {}
    for edge in edges:
        source = edge["from_category"]
        target = edge["to_category"]
        if source == target or _reaches(adjacent, target, source):
            rejected.append(
                {
                    "evidence_ids": list(edge["evidence_ids"]),
                    "from_category": source,
                    "to_category": target,
                    "reason": "ordering would loop",
                }
            )
            continue
        kept.append(edge)
        adjacent.setdefault(source, set()).add(target)
    return kept, rejected


def _reaches(adjacent: dict[str, set[str]], start: str, target: str) -> bool:
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adjacent.get(node, ()))
    return False


def _hosts(signals: list[dict], kinds: set[str]) -> set[str]:
    found = set()
    for signal in signals:
        if signal.get("kind") not in kinds:
            continue
        host = str((signal.get("numbers") or {}).get("host") or "")
        detail = signal.get("detail") or ""
        if not host:
            match = re.search(r"\bhost=([A-Za-z0-9._-]+)", detail)
            host = match.group(1) if match else ""
        if host:
            found.add(host)
    return found
