"""Deterministic evidence requirements.

A stored evidence id is not support. The cited text has to satisfy the claim's
category. This module does not call a model and does not score confidence from
model output.
"""

from __future__ import annotations

import re
from typing import Any

VERIFIED = "verified"
INFERENCE = "supported_inference"
HYPOTHESIS = "hypothesis"
INSUFFICIENT = "insufficient_evidence"
REJECTED = "rejected"

_HOLD = re.compile(
    r"held_duration_ms|checkout_duration_ms|checkin_duration_ms|"
    r"graph[_ ]duration|request[_ ]duration|graph execution|connection checkout|connection checked out",
    re.I,
)
_SQL = re.compile(r"\b(?:select|insert|update|delete|with)\b", re.I)
_SLOW_LABEL = re.compile(r"slow\s+quer(?:y|ies)", re.I)
_NON_QUERY_FIELD = re.compile(
    r"(?:held|checkout|checkin|graph|request)_duration(?:_ms)?\s*[:=]\s*\d+"
    r"|graph execution(?: started)?.{0,80}?duration(?:_ms)?\s*[:=]\s*\d+"
    r"|request duration(?:_ms)?\s*[:=]\s*\d+",
    re.I,
)
_EXEC_DURATION = re.compile(
    r"(?:query|statement|execution)\s+duration(?:_ms)?\s*[:=]?\s*(\d+)"
    r"|execution\s+took\s+(\d+)\s*ms"
    r"|(?<![a-z_])duration(?:_ms)?\s*[:=]\s*(\d+)"
    r"|\b(\d{3,})\s*ms\b",
    re.I,
)
_QUERY_IDENTITY = re.compile(
    r"db\.statement\s*[:=]|(?:query|statement)\s*[:=]\s*\S+",
    re.I,
)
_SLOW_TARGET = re.compile(r"\bon\s+[a-z_][a-z0-9_]*\b", re.I)
_QUEUEPOOL = re.compile(r"queuepool limit of size\s+\d+", re.I)
_POOL_TIMEOUT = re.compile(r"pool timeout|checkout timeout|queuepool.{0,80}timed out", re.I)
_TOO_MANY = re.compile(
    r"too many clients|too many connections|remaining connection slots|connection pool exhausted",
    re.I,
)
_CHECKOUT_WAIT = re.compile(r"checkout_wait_ms\s*[:=]\s*\d+|waiting for a (?:database )?connection", re.I)
_POOL_GAUGE = re.compile(r"pool_used\s*[:=]\s*(\d+).{0,40}pool_max\s*[:=]\s*(\d+)|pool_max\s*[:=]\s*(\d+).{0,40}pool_used\s*[:=]\s*(\d+)", re.I)
_LOCK_WAIT = re.compile(r"lock wait|waiting for lock|lock timeout", re.I)
_DEADLOCK = re.compile(r"\bdeadlock\b", re.I)
_LOCK_BLOCKING = re.compile(
    r"blocking[_\s-]?(?:pid|transaction|session)|pg_locks|blocked by (?:process|transaction|session|pid)",
    re.I,
)
_EXPLAIN = re.compile(r"explain(?:\s+analyze)?\b|seq scan|rows removed by filter", re.I)
_INDEX_META = re.compile(r"pg_indexes|indexdef|create index", re.I)
_SQL_FILTER = re.compile(r"\b(?:where|join)\b", re.I)
_REDIS = re.compile(r"refused|econnrefused|6379|connection reset|loading redis|unavailable|connection failed", re.I)
_NEGATION = re.compile(
    r"\b(?:not|no|without|absent|missing|does not|do not|cannot|isn't|is not|was not|were not)\b",
    re.I,
)
_QUOTE = re.compile(r'"([^"]{8,})"')
_EVIDENCE_ID = re.compile(r"\bev-[a-z0-9-]+\b", re.I)
_SQL_STATEMENT = re.compile(
    r"\b(?:select|insert|update|delete)\b[\s\S]{0,240}?(?:;|$)",
    re.I,
)

_ASSERT = {
    "slow_query": re.compile(
        r"slow\s+quer(?:y|ies)|sql execution|execution duration|measured query|long-running quer|query that ran",
        re.I,
    ),
    "lock_contention": re.compile(r"lock contention|lock wait|deadlock|blocking transaction", re.I),
    "missing_index": re.compile(r"\bindex\b|seq scan", re.I),
    "connection_pool_exhaustion": re.compile(r"pool exhaustion|queuepool|connection pool exhausted|connection pool rejected", re.I),
}

_MISSING = {
    "slow_query": "A SQL statement or database span with a measured execution duration.",
    "lock_contention": "A blocking transaction, pg_locks snapshot, or deadlock detail from the same window.",
    "missing_index": "The SQL text, its WHERE or JOIN columns, EXPLAIN ANALYZE output, and index metadata.",
    "connection_pool_exhaustion": "A QueuePool limit, pool checkout timeout, or server connection refusal.",
    "redis_connection_failure": "A Redis connection error from the cited client.",
}

_NEXT = {
    "slow_query": "Collect the statement text and its execution duration from the database or a query span.",
    "lock_contention": "Collect pg_locks or pg_stat_activity with the blocking pid for the same timestamp.",
    "missing_index": "Collect the query, EXPLAIN ANALYZE, and pg_indexes for that table before adding an index.",
    "connection_pool_exhaustion": "Collect pool checkout counts and the server's connection refusal log.",
    "redis_connection_failure": "Collect the Redis client error and the address it failed to reach.",
}


def _compact(text: str, limit: int = 180) -> str:
    return " ".join(str(text or "").split())[:limit]


def _norm(text: str) -> str:
    return " ".join(str(text or "").split()).lower()


def appears_in(quote: str, content: str) -> bool:
    needle = _norm(quote)
    return bool(needle) and needle in _norm(content)


def has_query_identity(text: str) -> bool:
    """A SQL statement, db.statement, or a slow-query log that names the query."""

    if _SQL.search(text) or _QUERY_IDENTITY.search(text):
        return True
    return bool(_SLOW_LABEL.search(text) and _SLOW_TARGET.search(text))


def _execution_numbers(text: str) -> list[int]:
    """Durations that are not hold, checkout, graph, or request intervals."""

    scrubbed = _NON_QUERY_FIELD.sub(" ", text or "")
    values: list[int] = []
    for match in _EXEC_DURATION.finditer(scrubbed):
        raw = next(group for group in match.groups() if group)
        values.append(int(raw))
    return values


def execution_duration_ms(text: str) -> int | None:
    values = [value for value in _execution_numbers(text) if value >= 1000]
    return max(values) if values else None


def is_hold_duration(text: str) -> bool:
    """A checkout, hold, graph, or request interval is not a SQL execution duration."""

    if has_query_identity(text):
        return False
    return _HOLD.search(text) is not None


def is_measured_query(text: str) -> bool:
    """Identity and a measured execution duration must be on the same row."""

    if not has_query_identity(text):
        return False
    return execution_duration_ms(text) is not None


def is_unidentified_query_duration(text: str) -> bool:
    """A duration that names a query or execution but does not identify the statement."""

    if has_query_identity(text) or is_hold_duration(text):
        return False
    if execution_duration_ms(text) is None:
        return False
    return bool(_SLOW_LABEL.search(text) or re.search(r"(?:query|statement|execution)\s+duration|execution\s+took", text, re.I))


def correlation_keys(row: dict) -> set[str]:
    """Ids that can tie a statement to its duration. Service name and timestamp do not."""

    keys: set[str] = set()
    attributes = row.get("attributes") or {}
    if isinstance(attributes, dict):
        for name in ("trace_id", "request_id", "query_id", "span_id"):
            value = str(attributes.get(name) or "").strip()
            if value:
                keys.add(f"{name}:{value.lower()}")
    text = str(row.get("content") or "")
    for match in re.finditer(
        r"(trace[_ ]?id|request[_ ]?id|query[_ ]?id|span[_ ]?id)\s*[:=]\s*([A-Za-z0-9_.:-]{3,})",
        text,
        re.I,
    ):
        keys.add(f"{re.sub(r'[\s_]+', '_', match.group(1).lower())}:{match.group(2).lower()}")
    return keys


def slow_query_support_ids(rows: list[dict]) -> list[str]:
    """Rows that verify a slow query, either alone or through one shared correlation id."""

    direct = [
        str(row.get("id"))
        for row in rows
        if row.get("id") and is_measured_query(str(row.get("content") or ""))
    ]
    if direct:
        return direct
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        for key in correlation_keys(row):
            grouped.setdefault(key, []).append(row)
    chosen: list[str] = []
    for group in grouped.values():
        texts = [str(row.get("content") or "") for row in group]
        if any(has_query_identity(text) for text in texts) and any(execution_duration_ms(text) for text in texts):
            for row in group:
                evidence_id = str(row.get("id") or "")
                if evidence_id and evidence_id not in chosen:
                    chosen.append(evidence_id)
    return chosen


def is_direct_pool(text: str) -> bool:
    if _QUEUEPOOL.search(text) and re.search(r"reached|timed out|exhaust", text, re.I):
        return True
    if _POOL_TIMEOUT.search(text) or _TOO_MANY.search(text) or _CHECKOUT_WAIT.search(text):
        return True
    gauge = _POOL_GAUGE.search(text)
    if gauge:
        numbers = [int(group) for group in gauge.groups() if group]
        if len(numbers) >= 2 and max(numbers) <= min(numbers) * 2 and numbers[0] >= numbers[1]:
            return True
        used = int(gauge.group(1) or gauge.group(4) or 0)
        limit = int(gauge.group(2) or gauge.group(3) or 0)
        if limit and used >= limit:
            return True
    return False


def is_pool_config(text: str) -> bool:
    lowered = text.lower()
    return "pool_size" in lowered and "max_connections" in lowered and "instances" in lowered


def is_lock_wait(text: str) -> bool:
    return bool(_LOCK_WAIT.search(text) or _DEADLOCK.search(text))


def is_lock_blocking(text: str) -> bool:
    return bool(_LOCK_BLOCKING.search(text) or _DEADLOCK.search(text))


def is_explain(text: str) -> bool:
    return bool(_EXPLAIN.search(text))


def is_index_metadata(text: str) -> bool:
    return bool(_INDEX_META.search(text))


def is_sql_filter(text: str) -> bool:
    return bool(_SQL.search(text) and _SQL_FILTER.search(text))


def is_redis_failure(text: str) -> bool:
    lowered = text.lower()
    if "redis" not in lowered or re.search(r"\bping ok\b|\bredis ping ok\b", lowered):
        return False
    return bool(_REDIS.search(text))


def row_meets(category: str, text: str) -> bool:
    if category == "slow_query":
        return is_measured_query(text)
    if category == "connection_pool_exhaustion":
        return is_direct_pool(text) or is_pool_config(text)
    if category == "lock_contention":
        return is_lock_wait(text) or is_lock_blocking(text)
    if category == "missing_index":
        return is_sql_filter(text) or is_explain(text) or is_index_metadata(text)
    if category == "redis_connection_failure":
        return is_redis_failure(text)
    return False


def category_satisfied(category: str, texts: list[str]) -> bool:
    if category == "missing_index":
        return any(is_sql_filter(text) for text in texts) and any(is_explain(text) for text in texts) and any(
            is_index_metadata(text) for text in texts
        )
    if category == "lock_contention":
        return any(is_lock_wait(text) for text in texts) and any(is_lock_blocking(text) for text in texts)
    if category == "connection_pool_exhaustion":
        return any(is_direct_pool(text) for text in texts)
    if category == "slow_query":
        return any(is_measured_query(text) for text in texts)
    if category == "redis_connection_failure":
        return any(is_redis_failure(text) for text in texts)
    return False


def _asserts(statement: str, category: str) -> bool:
    pattern = _ASSERT.get(category)
    if pattern is None:
        return False
    match = pattern.search(statement)
    if match is None:
        return False
    window = statement[max(0, match.start() - 24) : match.end()]
    return _NEGATION.search(window) is None


def asserted_categories(statement: str) -> list[str]:
    return [category for category in _ASSERT if _asserts(statement, category)]


def _quotes_for(text: str) -> list[str]:
    span = _compact(text)
    return [span] if span else []


def index_target(rows: list[dict]) -> tuple[str, str]:
    blob = "\n".join(str(row.get("content") or "") for row in rows)
    table = ""
    for pattern in (
        r"seq scan on\s+([a-z_][a-z0-9_]*)",
        r"\bfrom\s+([a-z_][a-z0-9_]*)",
        r"\bjoin\s+([a-z_][a-z0-9_]*)",
        r"\b(?:update|into)\s+([a-z_][a-z0-9_]*)",
        r"on\s+([a-z_][a-z0-9_]*)\s*\(",
    ):
        match = re.search(pattern, blob, re.I)
        if match:
            table = match.group(1)
            break
    columns: list[str] = []
    for pattern in (
        r"\b(?:where|and|on)\s+([a-z_][a-z0-9_.]*)\s*=",
        r"filter:\s*\(?([a-z_][a-z0-9_.]*)",
        r"\(([a-z_][a-z0-9_, ]*)\)\s*$",
    ):
        for match in re.finditer(pattern, blob, re.I):
            for part in match.group(1).split(","):
                name = part.strip().split(".")[-1]
                if name and name.lower() not in {"on", "select"} and name not in columns:
                    columns.append(name)
    return table, ", ".join(columns[:4])


def index_evidence_present(rows: list[dict]) -> bool:
    texts = [str(row.get("content") or "") for row in rows]
    return category_satisfied("missing_index", texts)


def verify_hypothesis(hypothesis: dict, rows_by_id: dict[str, dict]) -> dict:
    """Set verification fields from the cited rows. Model confidence is ignored."""

    details = hypothesis.setdefault("details", {})
    if not isinstance(details, dict):
        details = {}
        hypothesis["details"] = details
    category = str(hypothesis.get("category") or "")
    supporting = [str(item) for item in hypothesis.get("supporting") or []]
    rows = [rows_by_id[item] for item in supporting if item in rows_by_id]
    texts = [str(row.get("content") or "") for row in rows]
    classification = str(details.get("classification") or "")
    quotes = [quote for text in texts for quote in _quotes_for(text)][:8]
    missing = list(hypothesis.get("missing") or [])
    steps = list(details.get("recommended_next_steps") or [])
    gated = category in _ASSERT or category == "redis_connection_failure"

    if gated:
        if category == "slow_query":
            matched = slow_query_support_ids(rows)
            satisfied = bool(matched)
        else:
            matched = [
                str(row.get("id"))
                for row, text in zip(rows, texts, strict=True)
                if row.get("id") and row_meets(category, text)
            ]
            satisfied = category_satisfied(category, texts)
        if satisfied and matched:
            hypothesis["supporting"] = matched
            quotes = [quote for row in rows if str(row.get("id")) in matched for quote in _quotes_for(str(row.get("content") or ""))][:8]
            status = VERIFIED
            evidence_type = "direct"
        else:
            status = INFERENCE if rows else INSUFFICIENT
            evidence_type = "inferred"
            if category in _MISSING and _MISSING[category] not in missing:
                missing.append(_MISSING[category])
            if category in _NEXT and _NEXT[category] not in steps:
                steps.append(_NEXT[category])
            if category == "slow_query":
                hypothesis["confidence"] = "low"
                details["classification"] = "hypothesis"
                status = HYPOTHESIS if rows else INSUFFICIENT
                evidence_type = "inferred"
                hypothesis["description"] = (
                    "A slow SQL query was not verified. The duration is not on the same row as a "
                    "SQL statement, db.statement, or an identified slow-query entry."
                )
        if status == VERIFIED and category == "lock_contention" and not any(is_lock_blocking(text) for text in texts):
            status = INFERENCE
            evidence_type = "inferred"
    elif classification in {"hypothesis", "missing"} or category in {
        "suspicious_api_key",
        "credential_exposure",
        "data_exfiltration",
        "authentication_anomaly",
    }:
        status = HYPOTHESIS
        evidence_type = "inferred"
    elif classification == "inference" or details.get("relation") in {"temporal", "unverified"}:
        status = INFERENCE
        evidence_type = "inferred"
    elif rows and classification in {"observed", "derived", ""}:
        status = VERIFIED if classification in {"observed", "derived"} or supporting else INFERENCE
        evidence_type = "derived" if classification == "derived" or details.get("calculation") else "direct"
        if classification == "" and supporting:
            status = VERIFIED
            evidence_type = "direct"
    else:
        status = INSUFFICIENT
        evidence_type = "inferred"

    if category == "connection_pool_exhaustion" and not any(is_direct_pool(text) for text in texts):
        status = INFERENCE
        evidence_type = "derived" if details.get("calculation") else "inferred"
        note = "Configured pool capacity is not observed checkout exhaustion."
        if note not in missing:
            missing.append(note)

    details["verification_status"] = status
    details["supporting_quotes"] = quotes
    details["evidence_type"] = evidence_type
    details["recommended_next_steps"] = steps
    hypothesis["missing"] = missing
    if status == INSUFFICIENT:
        hypothesis["confidence"] = "low"
    return hypothesis


def enforce(hypotheses: list[dict], items: list[dict]) -> list[dict]:
    rows_by_id = {str(item.get("id")): item for item in items if item.get("id")}
    for hypothesis in hypotheses:
        verify_hypothesis(hypothesis, rows_by_id)
    return [item for item in hypotheses if item.get("supporting")]


def statement_text(text: str) -> str:
    return str(text or "").split(" Cited:")[0]


def category_conflict(statement: str, content: str) -> bool:
    asserted = asserted_categories(statement)
    if not asserted:
        return False
    return not any(row_meets(category, content) for category in asserted)


def verify_claim(claim: dict, rows_by_id: dict[str, dict]) -> dict[str, Any] | None:
    """Reject a claim whose ids, quotes, or category are not in the cited rows.

    Returns extra fields to store, or None when the claim must be dropped.
    """

    ids = [str(item) for item in claim.get("evidence_ids") or []]
    if not ids or any(item not in rows_by_id for item in ids):
        return None
    text = str(claim.get("text") or "")
    statement = statement_text(text)
    rows = [rows_by_id[item] for item in ids]
    texts = [str(row.get("content") or "") for row in rows]
    for quote in _QUOTE.findall(text):
        if not any(appears_in(quote, content) for content in texts):
            return None
    for anchor in claim.get("anchors") or []:
        if isinstance(anchor, dict):
            span = str(anchor.get("span") or "")
            evidence_id = str(anchor.get("evidence_id") or "")
            content = str((rows_by_id.get(evidence_id) or {}).get("content") or "")
            if span and not appears_in(span, content):
                return None
    asserted = asserted_categories(statement)
    classification = str(claim.get("classification") or "")
    support = str(claim.get("support") or "")
    if asserted and not any(category_satisfied(category, texts) for category in asserted):
        if classification in {"observed", "derived"} or support in {"observed", "calculated"} or claim.get("claim_type") in {
            "root_cause",
            "causal",
        }:
            return None
        return {
            "verification_status": HYPOTHESIS,
            "classification": HYPOTHESIS,
            "support": "unconfirmed",
            "evidence_type": "inferred",
            "missing_evidence": [_MISSING[category] for category in asserted if category in _MISSING],
            "recommended_next_steps": [_NEXT[category] for category in asserted if category in _NEXT],
        }
    if any(category_conflict(statement, content) for content in texts):
        if classification in {"observed", "derived"} or support in {"observed", "calculated"}:
            return None
    status = {
        "observed": VERIFIED,
        "derived": VERIFIED,
        "inference": INFERENCE,
        "hypothesis": HYPOTHESIS,
        "missing": INSUFFICIENT,
    }.get(classification, INFERENCE)
    if asserted and any(category_satisfied(category, texts) for category in asserted):
        status = VERIFIED
    return {
        "verification_status": claim.get("verification_status") or status,
        "evidence_type": claim.get("evidence_type") or ("direct" if status == VERIFIED else "inferred"),
        "supporting_quotes": claim.get("supporting_quotes") or [],
        "missing_evidence": claim.get("missing_evidence") or [],
        "recommended_next_steps": claim.get("recommended_next_steps") or [],
        "finding_id": claim.get("finding_id") or claim.get("claim_id") or "",
        "confidence": claim.get("confidence") or "",
        "causal_relationship": claim.get("causal_relationship") or "",
    }


def find_artifacts(kind: str, rows: list[dict]) -> list[dict[str, str]]:
    """Re-read original rows for a requested artifact. Ids come from the rows."""

    found: list[dict[str, str]] = []
    for row in rows:
        text = str(row.get("content") or "")
        evidence_id = str(row.get("id") or "")
        if not evidence_id or not text:
            continue
        matched = False
        if kind == "sql" and _SQL.search(text):
            matched = True
        elif kind == "query_duration" and is_measured_query(text):
            matched = True
        elif kind == "lock" and (is_lock_wait(text) or is_lock_blocking(text)):
            matched = True
        elif kind == "index" and is_index_metadata(text):
            matched = True
        elif kind == "explain" and is_explain(text):
            matched = True
        elif kind == "db_span" and re.search(r"\bspan\b", text, re.I) and (_SQL.search(text) or re.search(r"db\.statement", text, re.I)):
            matched = True
        if matched:
            found.append({"id": evidence_id, "kind": kind, "quote": _compact(text)})
    return found


_TOPIC = {
    "slow_query": re.compile(
        r"\b(?:sql|quer(?:y|ies)|statements?|database statement|database execution|db\.statement|slow sql)\b",
        re.I,
    ),
    "lock_contention": re.compile(r"\b(?:lock contention|lock wait|deadlock|blocking (?:pid|transaction|session))\b", re.I),
    "missing_index": re.compile(r"\b(?:index|seq scan|sequential scan)\b", re.I),
    "connection_pool_exhaustion": re.compile(r"\b(?:pool exhaustion|queuepool|connection pool)\b", re.I),
    "redis_connection_failure": re.compile(r"\bredis\b", re.I),
}
_DENIAL = re.compile(
    r"\b(?:no|not|never|without|cannot|can't|does not|do not|did not|is not|was not|were not|hypothesis)\b",
    re.I,
)
_SCOPED_DENIAL = re.compile(
    r"\b(?:there is no|there are no|does not|do not|did not|cannot|can't|is not|was not|were not|"
    r"is only a hypothesis|not a|never|without)\b",
    re.I,
)
_AFFIRM = re.compile(
    r"\b(?:verified|confirmed|responsible|caused|causes|cause|triggered|triggers|trigger|"
    r"explains|explained|explain|underlying reason|root cause|led to|due to|because)\b",
    re.I,
)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", str(text or "").strip())
    return [part.strip() for part in parts if part.strip()]


def _clauses(sentence: str) -> list[str]:
    parts = re.split(r"\s*(?:;|,|\bbut\b|\bhowever\b|\band\b)\s*", sentence, flags=re.I)
    return [part.strip() for part in parts if part.strip()] or [sentence]


def _clause_stance(clause: str) -> str:
    """denied, affirmed, or unknown.

    A negation that covers the clause stays denied. A denial word sitting next to a
    cause verb, without that scope, is unknown and fails closed.
    """

    denied = _DENIAL.search(clause) is not None
    affirmed = _AFFIRM.search(clause) is not None
    if denied and affirmed:
        return "denied" if _SCOPED_DENIAL.search(clause) else "unknown"
    if denied:
        return "denied"
    if affirmed:
        return "affirmed"
    return "unknown"


def _verified_topic(clause: str, verified_categories: set[str]) -> bool:
    return any(pattern.search(clause) for category, pattern in _TOPIC.items() if category in verified_categories)


def causal_claim_issues(text: str, verified_categories: set[str]) -> list[str]:
    """Reject an unverified cause. An unclear sentence about that cause fails closed."""

    issues: list[str] = []
    for sentence in _sentences(text):
        clauses = _clauses(sentence)
        for category, pattern in _TOPIC.items():
            if category in verified_categories:
                continue
            topic_clauses = [clause for clause in clauses if pattern.search(clause)]
            if not topic_clauses:
                continue
            stances = [_clause_stance(clause) for clause in topic_clauses]
            other_affirmed = any(
                _clause_stance(clause) == "affirmed" and not _verified_topic(clause, verified_categories)
                for clause in clauses
                if clause not in topic_clauses
            )
            label = category.replace("_", " ")
            if any(stance == "affirmed" for stance in stances) or other_affirmed:
                issues.append(f"{label} is stated as a cause and is not a verified finding.")
            elif any(stance == "unknown" for stance in stances):
                issues.append(f"A sentence about {label} is not clearly negated, so it was not accepted.")
    return issues


def guard_answer(text: str, rows: list[dict], verified_categories: set[str]) -> tuple[bool, list[str]]:
    """Reject model text that states an unverified cause or invents a citation."""

    reasons: list[str] = []
    statement = text or ""
    known_ids = {str(row.get("id") or "") for row in rows}
    blob = "\n".join(str(row.get("content") or "") for row in rows)
    for evidence_id in _EVIDENCE_ID.findall(statement):
        if evidence_id not in known_ids:
            reasons.append(f"Unknown evidence id {evidence_id}.")
    for match in re.finditer(r"blocking[_\s-]?pid(?:\s+is)?\s*[:=]?\s*(\d+)", statement, re.I):
        pid = match.group(1)
        if not re.search(rf"\b{re.escape(pid)}\b", blob):
            reasons.append(f"Blocking pid {pid} is not in the stored evidence.")
    reasons.extend(causal_claim_issues(statement, verified_categories))
    for match in _SQL_STATEMENT.finditer(statement):
        snippet = _compact(match.group(0), 240)
        if snippet and not appears_in(snippet, blob) and not any(appears_in(snippet, str(row.get("content") or "")) for row in rows):
            reasons.append("The reply contains a SQL statement that is not in the stored evidence.")
            break
    for match in re.finditer(r"\b(\d{3,})\s*ms\b|duration(?:_ms)?\s*[:=]\s*(\d+)", statement, re.I):
        raw = next(group for group in match.groups() if group)
        present = re.search(
            rf"(?<![a-z_])(?:duration(?:_ms)?\s*[:=]\s*{re.escape(raw)}\b|{re.escape(raw)}\s*ms\b)",
            blob,
            re.I,
        )
        if present is None:
            reasons.append(f"Duration {raw} ms is not in the stored evidence.")
            break
    return (not reasons, reasons)
