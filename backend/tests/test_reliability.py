"""Invariants that should hold when the evidence changes shape."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.errors import RateLimitError
from app.evidence.engine import analyze_evidence
from app.rate_limit import MemoryRateLimiter
from app.services.followups import deterministic_followup
from tests.test_investigation_scenarios import _evidence

CATALOG = Path(__file__).parent / "fixtures" / "investigations" / "catalog.json"


def _case(name: str) -> dict:
    cases = json.loads(CATALOG.read_text(encoding="utf-8"))
    return next(item for item in cases if item["name"] == name)


def _run(name: str):
    case = _case(name)
    evidence, _injection = _evidence(case)
    result = analyze_evidence(evidence, title=case["title"], description=case["description"])
    assert result is not None
    return evidence, result


def test_duplicate_rows_do_not_increase_independent_support():
    evidence, first = _run("pool_exhaustion")
    clones = []
    for row in evidence:
        clones.append(row)
        clones.append({**row, "id": f"{row['id']}-copy"})
    second = analyze_evidence(clones, title="Checkout cannot open database sessions", description="Attached files are the only evidence.")
    assert second is not None
    assert second["leading_category"] == first["leading_category"]
    assert second["challenge"]["independent_clusters"] <= first["challenge"]["independent_clusters"]


def test_removing_the_only_refusals_drops_strong_support():
    evidence, first = _run("pool_exhaustion")
    assert first["hypotheses"][0]["details"]["support_label"] == "strongly_supported"
    kept = [row for row in evidence if "too many clients" not in row["content"] and "remaining connection" not in row["content"]]
    second = analyze_evidence(kept, title="Checkout cannot open database sessions", description="Attached files are the only evidence.")
    assert second is not None
    assert second["hypotheses"][0]["details"]["support_label"] != "strongly_supported"


def test_stripping_timezones_does_not_make_a_longer_timeline():
    evidence, first = _run("upstream_timeout")
    stripped = []
    for row in evidence:
        content = row["content"].replace("Z", "")
        attributes = dict(row.get("attributes") or {})
        attributes["timezone_known"] = False
        stripped.append({**row, "content": content, "timestamp": "", "attributes": attributes})
    second = analyze_evidence(stripped, title="Checkout waits on payments", description="API latency rose.")
    assert second is not None
    assert len(second["timeline"]) <= len(first["timeline"])


def test_a_deploy_after_the_errors_is_not_the_original_trigger():
    evidence, _first = _run("bad_deployment")
    moved = []
    for row in evidence:
        content = row["content"].replace("2026-04-01T10:00:00Z", "2026-04-01T10:30:00Z")
        timestamp = row.get("timestamp")
        if "deployment started" in content:
            timestamp = "2026-04-01T10:30:00+00:00"
        moved.append({**row, "content": content, "timestamp": timestamp})
    second = analyze_evidence(moved, title="Errors started after a release", description="Do not treat the diff as proof.")
    assert second is not None
    deploy = next(item for item in second["hypotheses"] if item["category"] == "bad_deployment")
    assert deploy["contradicting"]
    assert deploy["details"]["support_label"] == "contradicted"


def test_unrelated_redis_does_not_replace_the_pool():
    evidence, first = _run("pool_exhaustion")
    extra = {
        "id": "ev-extra-redis",
        "source_type": "log",
        "source_ref": "app.log",
        "content": "2026-04-01T10:19:00Z ERROR redis connection refused 6379",
        "timestamp": "2026-04-01T10:19:00+00:00",
        "attributes": {"timezone_known": True, "filename": "app.log"},
        "service": "",
        "simulated": False,
    }
    second = analyze_evidence([*evidence, extra], title="Checkout cannot open database sessions", description="Attached files are the only evidence.")
    assert second is not None
    assert second["leading_category"] == first["leading_category"]
    assert not any(
        edge["from_category"] == "redis_connection_failure" or edge["to_category"] == "redis_connection_failure"
        for edge in second["propagation"]
    )


def test_the_same_follow_up_cites_the_same_rows():
    evidence, result = _run("pool_exhaustion")
    record = {
        "evidence": evidence,
        "report": {"root_cause": {"category": result["leading_category"]}, "claims": result["claims"]},
        "context": {"title": "Checkout cannot open database sessions", "description": "Attached files are the only evidence."},
    }
    first = deterministic_followup("reassess the root cause", record)
    second = deterministic_followup("reassess the root cause", record)
    assert first == second
    assert "Cited evidence:" in first


def test_organizations_do_not_share_a_rate_limit():
    limiter = MemoryRateLimiter()
    limiter.allow("rl:incident:org-a", 1, 60)
    with pytest.raises(RateLimitError) as raised:
        limiter.allow("rl:incident:org-a", 1, 60)
    assert raised.value.retry_after >= 1
    limiter.allow("rl:incident:org-b", 1, 60)


def test_expired_rate_limit_keys_are_dropped():
    limiter = MemoryRateLimiter()
    limiter._hits["rl:incident:old"] = [0.0]
    limiter.allow("rl:incident:new", 1, 60)
    assert "rl:incident:old" not in limiter._hits


def test_a_middle_failure_survives_a_repeated_error():
    from app.files.extract import extract

    noise = "2026-04-01T08:00:00Z ERROR checkout request_id=noise status=500\n"
    middle = (
        "2026-04-01T12:00:00Z ERROR checkout upstream timed out calling payments\n"
        "2026-04-01T12:05:00Z WARN checkout recovered error_rate=0\n"
    )
    body = noise * 1500 + middle + noise * 1500
    fragments, _injection = extract("app.log", body.encode())
    events = [item for item in fragments if (item.get("attributes") or {}).get("role") != "parent"]
    blob = " ".join(item["content"] for item in events)
    assert "upstream timed out" in blob
    assert "recovered" in blob
    parent = fragments[0]["attributes"]
    assert parent["selection"]["duplicate_copies_omitted"] > 0
    assert parent["selection"]["stored"] < parent["selection"]["examined"]
    assert "duplicate_budget" in parent["omit_reasons"]
    assert "stratified_cap" in parent["omit_reasons"]
    allowed = {"ends", "time_span", "first_of_kind", "duplicate_representative", "fill"}
    assert {item["attributes"].get("selection_reason") for item in events} <= allowed


def test_the_same_file_selects_the_same_lines():
    from app.evidence.parsers import parse_file

    noise = "2026-04-01T08:00:00Z ERROR checkout request_id=noise status=500\n"
    middle = "2026-04-01T12:00:00Z ERROR checkout upstream timed out calling payments\n"
    body = (noise * 800 + middle + noise * 800).encode()
    first = parse_file("app.log", body)
    second = parse_file("app.log", body)
    assert [event["attributes"]["line"] for event in first["events"]] == [
        event["attributes"]["line"] for event in second["events"]
    ]
    assert [event["attributes"]["selection_reason"] for event in first["events"]] == [
        event["attributes"]["selection_reason"] for event in second["events"]
    ]


def test_the_same_evidence_has_one_fingerprint():
    evidence, first = _run("pool_exhaustion")
    second = analyze_evidence(
        evidence,
        title="Checkout cannot open database sessions",
        description="Attached files are the only evidence.",
    )
    assert second is not None
    assert first["fingerprint"]["value"] == second["fingerprint"]["value"]
    assert first["fingerprint"]["rules_version"] == "evidence-7"
    assert first["fingerprint"]["parser_version"] == "lines-6"
    assert "narrative" not in first["fingerprint"]
    assert first["fingerprint"]["support_label"]
    from app.evidence.engine import SELECTION_VERSION, _fingerprint

    rows = [{"id": "b", "content": "two"}, {"id": "a", "content": "one"}]
    same = _fingerprint(list(reversed(rows)))
    assert same["value"] == _fingerprint(rows)["value"]
    assert _fingerprint([{"id": "a", "content": "one", "summary": "alpha"}])["value"] == _fingerprint(
        [{"id": "a", "content": "one", "summary": "beta"}]
    )["value"]
    assert _fingerprint(rows)["value"] != _fingerprint([{"id": "a", "content": "changed"}])["value"]
    assert _fingerprint(rows)["value"] != _fingerprint(rows + [{"id": "c", "content": "three"}])["value"]
    import app.evidence.engine as engine

    engine.SELECTION_VERSION = "spans-other"
    try:
        assert _fingerprint(rows)["value"] != same["value"]
    finally:
        engine.SELECTION_VERSION = SELECTION_VERSION
    assert first["hypotheses"][0]["details"]["support_label"] == second["hypotheses"][0]["details"]["support_label"]
    assert [edge["relation"] for edge in first["propagation"]] == [edge["relation"] for edge in second["propagation"]]


def test_a_report_without_a_fingerprint_cannot_be_compared():
    from app.api.v1.routes import _evidence_delta

    missing = _evidence_delta({"fingerprint": {"value": "abc"}}, {"fingerprint": {}}, True)
    assert missing is not None
    assert missing["available"] is False
    assert "no fingerprint" in missing["reason"]
    assert "new_ids" not in missing
    assert _evidence_delta({"fingerprint": {"value": "abc"}}, {}, False) is None


def test_without_a_named_file_recomputes():
    evidence, result = _run("pool_exhaustion")
    record = {
        "evidence": evidence,
        "report": {"root_cause": {"category": result["leading_category"]}, "claims": result["claims"]},
        "context": {"title": "Checkout cannot open database sessions", "description": "Attached files are the only evidence."},
    }
    answer = deterministic_followup("what changes without app.log", record)
    assert answer is not None
    assert "app.log" in answer
    assert "Previous conclusion (history)" in answer
    assert "holds" in answer


class _SharedRedis:
    def __init__(self, rows: dict) -> None:
        self.rows = rows

    async def eval(self, script: str, numkeys: int, key: str, window: int):
        del script, numkeys
        row = self.rows.setdefault(key, {"count": 0, "ttl": -1})
        row["count"] += 1
        if int(row["ttl"]) < 0:
            row["ttl"] = int(window)
        return [row["count"], row["ttl"]]


class _BrokenRedis:
    async def eval(self, script: str, numkeys: int, key: str, window: int):
        del script, numkeys, key, window
        raise RuntimeError("redis down")


async def test_two_callers_share_one_redis_window():
    from app.rate_limit import enforce_limit

    rows: dict = {}
    first = _SharedRedis(rows)
    second = _SharedRedis(rows)
    for _ in range(60):
        await enforce_limit(first, "rl:incident:org-shared", 60, 60)
    with pytest.raises(RateLimitError) as raised:
        await enforce_limit(second, "rl:incident:org-shared", 60, 60)
    assert raised.value.retry_after >= 1
    await enforce_limit(second, "rl:incident:org-other", 60, 60)
    assert rows["rl:incident:org-shared"]["ttl"] == 60


async def test_a_missing_redis_ttl_is_set():
    from app.rate_limit import enforce_limit

    rows: dict = {}
    client = _SharedRedis(rows)
    await enforce_limit(client, "rl:incident:org-ttl", 60, 60)
    assert rows["rl:incident:org-ttl"]["ttl"] == 60


async def test_a_redis_error_uses_the_process_local_limiter():
    from app.rate_limit import enforce_limit

    await enforce_limit(_BrokenRedis(), "rl:incident:org-fallback", 1, 60)
    with pytest.raises(RateLimitError):
        await enforce_limit(_BrokenRedis(), "rl:incident:org-fallback", 1, 60)


def test_evidence_delta_names_added_rows_and_a_changed_category():
    from app.api.v1.routes import _evidence_delta

    current = {
        "fingerprint": {"value": "bbb", "evidence_ids": ["ev-2"], "support_label": "moderately_supported"},
        "root_cause": {"category": "disk_exhaustion"},
    }
    prior = {
        "fingerprint": {"value": "aaa", "evidence_ids": ["ev-1"], "support_label": "strongly_supported"},
        "root_cause": {"category": "redis_connection_failure"},
    }
    delta = _evidence_delta(current, prior)
    assert delta is not None
    assert delta["new_ids"] == ["ev-2"]
    assert delta["missing_ids"] == ["ev-1"]
    assert delta["leading_category_changed"] is True
    same = _evidence_delta(prior, prior)
    assert same is not None
    assert same["new_ids"] == []
    assert same["missing_ids"] == []
    assert same["leading_category_changed"] is False
