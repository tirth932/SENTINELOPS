"""Duplicate and correlation links. Rows are kept. A copy is not a second observation."""

from __future__ import annotations

import re
from datetime import datetime

_TS = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
)
_NGINX_TS = re.compile(r"\[\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4}\]")
_SKEW_SECONDS = 5


def apply_relations(items: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Annotate duplicates and id joins. Timestamps are not rewritten."""

    rows = []
    for item in items:
        copy = dict(item)
        copy["attributes"] = dict(item.get("attributes") or {})
        rows.append(copy)
    _mark_duplicates(rows)
    _mark_repeats(rows)
    _mark_correlations(rows)
    skew = _clock_skew(rows)
    unknown = [
        {
            "evidence_id": item["id"],
            "timestamp_original": (item.get("attributes") or {}).get("timestamp_original"),
            "reason": "The timestamp has no timezone, so it was not placed on the UTC timeline.",
        }
        for item in rows
        if (item.get("attributes") or {}).get("timestamp_original") and not (item.get("attributes") or {}).get("timezone_known")
    ]
    notes = [
        {
            "evidence_id": item["id"],
            "duplicate_of": (item.get("attributes") or {}).get("duplicate_of"),
            "relation": (item.get("attributes") or {}).get("relation"),
            "correlated_with": (item.get("attributes") or {}).get("correlated_with") or [],
        }
        for item in rows
        if (item.get("attributes") or {}).get("duplicate_of")
        or (item.get("attributes") or {}).get("relation")
        or (item.get("attributes") or {}).get("correlated_with")
    ]
    return rows, notes, skew + [
        {
            "summary": item["reason"],
            "evidence_ids": [item["evidence_id"]],
            "kind": "timezone_unknown",
            "chosen_source": None,
        }
        for item in unknown
    ]


def independent_ids(ids: list[str], items: list[dict]) -> list[str]:
    """One id per duplicate cluster. Repeated hosts and different messages stay separate."""

    by_id = {item.get("id"): item for item in items}
    seen: list[str] = []
    clusters: set[str] = set()
    for evidence_id in ids:
        item = by_id.get(evidence_id) or {}
        cluster = (item.get("attributes") or {}).get("duplicate_of") or evidence_id
        if cluster in clusters:
            continue
        clusters.add(cluster)
        seen.append(evidence_id)
    return seen


def _message(item: dict) -> str:
    text = _NGINX_TS.sub(" ", item.get("content") or "")
    text = _TS.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _mark_duplicates(rows: list[dict]) -> None:
    groups: dict[tuple, list[dict]] = {}
    for item in rows:
        message = _message(item)
        if not message:
            continue
        key = (message, str(item.get("service") or ""), str(item.get("source_type") or ""))
        groups.setdefault(key, []).append(item)
    for group in groups.values():
        if len(group) < 2:
            continue
        canonical = group[0]["id"]
        for item in group[1:]:
            attrs = item["attributes"]
            attrs["duplicate_of"] = canonical
            attrs["relation"] = "exact_duplicate"
    by_message: dict[str, list[dict]] = {}
    for item in rows:
        if item["attributes"].get("duplicate_of"):
            continue
        message = _message(item)
        host = str(item["attributes"].get("host") or "")
        if message and host:
            by_message.setdefault(f"{message}|{host}", []).append(item)
    for group in by_message.values():
        stamps = {_stamp(item) for item in group}
        if len(group) < 2 or len(stamps) < 2:
            continue
        canonical = group[0]["id"]
        for item in group[1:]:
            item["attributes"]["duplicate_of"] = canonical
            item["attributes"]["relation"] = "probable_duplicate"


def _mark_repeats(rows: list[dict]) -> None:
    groups: dict[str, list[dict]] = {}
    for item in rows:
        message = _message(item)
        if message:
            groups.setdefault(message, []).append(item)
    for group in groups.values():
        hosts = {str(item["attributes"].get("host") or item["attributes"].get("pod") or "") for item in group}
        hosts.discard("")
        if len(hosts) < 2:
            continue
        for item in group:
            if item["attributes"].get("relation"):
                continue
            item["attributes"]["relation"] = "repeated_observation"


def _mark_correlations(rows: list[dict]) -> None:
    groups: dict[str, list[dict]] = {}
    for item in rows:
        attrs = item["attributes"]
        for key in ("trace_id", "request_id"):
            value = str(attrs.get(key) or "")
            if value:
                groups.setdefault(f"{key}:{value}", []).append(item)
    for group in groups.values():
        if len(group) < 2:
            continue
        ids = [item["id"] for item in group]
        for item in group:
            others = [evidence_id for evidence_id in ids if evidence_id != item["id"]]
            item["attributes"]["correlated_with"] = others
            if not item["attributes"].get("relation"):
                item["attributes"]["relation"] = "correlated"


def _clock_skew(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for item in rows:
        attrs = item["attributes"]
        if attrs.get("duplicate_of"):
            continue
        for key in ("trace_id", "request_id"):
            value = str(attrs.get(key) or "")
            if value and _when(item) is not None:
                groups.setdefault(f"{key}:{value}", []).append(item)
    found = []
    for key, group in groups.items():
        times = [stamp for stamp in (_when(item) for item in group) if stamp is not None]
        if len(times) < 2:
            continue
        gap = (max(times) - min(times)).total_seconds()
        if gap <= _SKEW_SECONDS:
            continue
        found.append(
            {
                "summary": (
                    f"The same {key.split(':', 1)[0].replace('_', ' ')} appears {int(gap)} seconds apart "
                    "across sources. Neither timestamp was changed."
                ),
                "evidence_ids": [item["id"] for item in group],
                "kind": "clock_skew",
                "gap_seconds": gap,
                "chosen_source": None,
                "possibilities": [
                    "The collectors may not share a clock.",
                    "The timestamps may describe different moments of the same request.",
                ],
            }
        )
    return found


def _stamp(item: dict) -> str:
    return str(item.get("timestamp") or (item.get("attributes") or {}).get("event_time") or "")


def _when(item: dict) -> datetime | None:
    raw = _stamp(item)
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
