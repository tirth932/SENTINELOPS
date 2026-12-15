"""Deterministic claim checks.

Token overlap, verbatim spans, arithmetic, and edge membership. This is not a
semantic entailment score and it does not call a model.
"""

from __future__ import annotations

import re
from typing import Any

from app.evidence.grounding import (
    asserted_categories,
    category_conflict,
    category_satisfied,
    statement_text,
)

_STOP = {
    "the",
    "this",
    "that",
    "with",
    "from",
    "have",
    "been",
    "were",
    "was",
    "are",
    "not",
    "and",
    "for",
    "after",
    "before",
    "when",
    "into",
    "only",
    "than",
    "while",
    "their",
    "there",
    "about",
    "your",
    "also",
    "then",
    "them",
    "they",
    "its",
    "but",
    "because",
    "which",
    "would",
    "could",
    "should",
    "service",
    "error",
    "info",
    "warn",
    "warning",
}
_TOKEN = re.compile(r"[a-z0-9][a-z0-9_.:/-]{3,}")
_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}t\d{2}:\d{2}:\d{2}(?:z|[+-]\d{2}:\d{2})")

CLAIM_TYPES = {
    "root_cause",
    "timeline",
    "causal",
    "calculation",
    "recovery",
    "security",
    "recommendation",
}
SUPPORT_LABELS = {"observed", "calculated", "inferred", "unconfirmed"}


def tokens(text: str) -> set[str]:
    found: set[str] = set()
    for raw in _TOKEN.findall(str(text or "").lower()):
        token = raw.strip(".:/")
        if len(token) < 4 or token in _STOP:
            continue
        if token.endswith("s") and not token.endswith("ss") and len(token) > 4:
            token = token[:-1]
        if token.isdigit():
            continue
        found.add(token)
    return found


def shares(left: str, right: str) -> bool:
    return bool(tokens(left) & tokens(right))


def snippet(content: str, limit: int = 140) -> str:
    return " ".join(str(content or "").split())[:limit]


def cite(text: str, rows: list[dict]) -> str:
    """Append a verbatim span for every cited row the statement does not already overlap."""

    extras: list[str] = []
    for row in rows:
        content = str(row.get("content") or "")
        span = snippet(content)
        if not span or shares(text, content) or span in text:
            continue
        extras.append(span)
    if not extras:
        return text
    quoted = "; ".join(f'"{item}"' for item in extras[:8])
    return f"{text} Cited: {quoted}"


def citation_id_valid(claim: dict, evidence: dict[str, dict]) -> bool:
    ids = [str(item) for item in claim.get("evidence_ids") or []]
    if not ids or not str(claim.get("text") or "").strip():
        return False
    return all(item in evidence and str(evidence[item].get("content") or "").strip() for item in ids)


def _row_supports(claim: dict, content: str) -> bool:
    """The statement has to meet the row. An appended citation cannot prove a gated cause."""

    full = str(claim.get("text") or "")
    statement = statement_text(full)
    if category_conflict(statement, content):
        return False
    if shares(statement, content):
        return True
    span = snippet(content)
    if span and span in statement:
        return True
    calculation = claim.get("calculation")
    if claim.get("support") == "calculated" and isinstance(calculation, dict):
        inputs = [
            str(calculation[key])
            for key in ("instances", "per_instance", "database_max")
            if calculation.get(key) is not None and str(calculation[key]) in content
        ]
        product = str(calculation.get("potential") or "")
        if inputs and product and product in statement:
            return True
    asserted = asserted_categories(statement)
    if asserted:
        return category_satisfied(asserted[0], [content]) and bool(span and span in full)
    if span and span in full:
        return True
    return False


def _edge_matches(claim: dict, propagation: list[dict]) -> bool:
    ids = {str(item) for item in claim.get("evidence_ids") or []}
    if not ids:
        return False
    for edge in propagation or []:
        edge_ids = {str(item) for item in edge.get("evidence_ids") or []}
        if not edge_ids or not edge_ids <= ids:
            continue
        if edge.get("established") is True and str(edge.get("basis") or "") not in {"observed", "measured", "calculated"}:
            return False
        if edge.get("established") is True:
            return False
        return True
    return False


def _contradictions_recorded(ids: list[str], conflicts: list[dict]) -> bool:
    recorded: set[str] = set()
    for conflict in conflicts or []:
        for item in conflict.get("evidence_ids") or []:
            recorded.add(str(item))
        for item in conflict.get("contradicting_ids") or []:
            recorded.add(str(item))
    return all(item in recorded for item in ids)


def material_support_ok(
    claim: dict,
    evidence: dict[str, dict],
    propagation: list[dict] | None = None,
    conflicts: list[dict] | None = None,
) -> bool:
    """An observed or calculated sentence must be carried by every cited row.

    A real evidence id whose text does not overlap the sentence fails. Causal
    claims must match a stored edge that is not established from time order.
    """

    support = str(claim.get("support") or "")
    kind = str(claim.get("claim_type") or "")
    text = str(claim.get("text") or "")
    ids = [str(item) for item in claim.get("evidence_ids") or []]
    if kind == "recommendation" and support == "observed":
        return False
    if kind == "timeline" and "timezone unknown" in text.lower() and support == "observed":
        return False
    if kind == "causal" and not _edge_matches(claim, list(propagation or [])):
        return False
    contradicting = [str(item) for item in claim.get("contradicting_ids") or []]
    if contradicting and not _contradictions_recorded(contradicting, list(conflicts or [])):
        return False
    if support == "observed" and len(ids) != len(set(ids)):
        return False
    if kind == "timeline" and support == "observed":
        blob = " ".join(str((evidence.get(item) or {}).get("content") or "") for item in ids).lower()
        stamps = _STAMP.findall(text.lower())
        if stamps and any(stamp not in blob for stamp in stamps):
            return False
    if support in {"observed", "calculated"}:
        if not ids:
            return False
        for evidence_id in ids:
            content = str((evidence.get(evidence_id) or {}).get("content") or "")
            if not _row_supports(claim, content):
                return False
    return True


def adversarial_citation_cases() -> list[dict[str, Any]]:
    """Finished analyses where a real evidence id does not support the sentence."""

    checkout = "2026-04-12T10:18:04Z ERROR checkout FATAL: sorry, too many clients already"
    payments = "2026-04-12T10:19:00Z INFO payments request completed status=200 path=/browse"
    evidence = {
        "ev-real": {"id": "ev-real", "content": checkout},
        "ev-other": {"id": "ev-other", "content": payments},
    }
    observed = {
        "claim_id": "cl-bad",
        "claim_type": "root_cause",
        "support": "observed",
        "contradicting_ids": [],
        "evidence_ids": ["ev-real"],
    }
    cases = [
        {
            "name": "unrelated",
            "claim": {**observed, "text": "The disk filled completely and no space remained on the volume."},
        },
        {
            "name": "partial",
            "claim": {
                **observed,
                "evidence_ids": ["ev-real", "ev-other"],
                "text": f"Checkout refused connections. Cited: \"{checkout}\"",
            },
        },
        {
            "name": "contradictory",
            "claim": {
                **observed,
                "text": f"Checkout refused connections. Cited: \"{checkout}\"",
                "contradicting_ids": ["ev-other"],
            },
            "conflicts": [],
        },
        {
            "name": "cross_service",
            "claim": {**observed, "text": "Payments refused the request after its own pool reached the configured maximum."},
        },
        {
            "name": "temporally_inconsistent",
            "claim": {
                **observed,
                "claim_type": "timeline",
                "text": "2026-04-12T23:59:59Z the checkout failure happened in a timezone unknown to the collector.",
            },
        },
        {
            "name": "duplicated",
            "claim": {
                **observed,
                "evidence_ids": ["ev-real", "ev-real"],
                "text": f"Two independent observations of a connection refusal. Cited: \"{checkout}\"",
            },
        },
        {
            "name": "exaggerated_cause",
            "claim": {
                **observed,
                "claim_type": "causal",
                "support": "inferred",
                "text": f"The checkout refusal caused the payments success. Cited: \"{checkout}\"",
            },
            "propagation": [],
        },
        {
            "name": "recommendation_as_fact",
            "claim": {
                **observed,
                "claim_type": "recommendation",
                "text": f"Raise the database maximum. Cited: \"{checkout}\"",
            },
        },
    ]
    for case in cases:
        case.setdefault("evidence", evidence)
        case.setdefault("propagation", [])
        case.setdefault("conflicts", [])
    return cases
