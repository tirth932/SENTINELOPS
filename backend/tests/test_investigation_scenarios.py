"""File-based investigations. These tests do not call a model."""

from __future__ import annotations

import json
from pathlib import Path

from app.evidence.engine import SECTION_KEYS, analyze_evidence
from app.evidence.evaluate import grade_analysis
from app.files.extract import extract

CATALOG = Path(__file__).parent / "fixtures" / "investigations" / "catalog.json"


ORIGINAL = {
    "pool_exhaustion",
    "connection_leak",
    "slow_query",
    "upstream_timeout",
    "redis_down",
    "memory_growth",
    "crash_loop",
    "bad_deployment",
    "suspicious_api_key",
    "credential_exposure",
    "disk_exhaustion",
    "network_failure",
    "measurement_mismatch",
    "autoscaling_failure",
    "queue_backlog",
}


def _body(case: dict, filename: str, body: str) -> str:
    repeat = case.get("repeat") or {}
    prefix = case.get("prefix") or ""
    if filename == "app.log" and repeat:
        body = (repeat["line"] * int(repeat["count"])) + body
    if filename == "app.log" and prefix:
        body = prefix + body
    return body


def _evidence(case: dict) -> tuple[list[dict], str | None]:
    rows: list[dict] = []
    injection_id = None
    index = 1
    for filename, body in case["files"].items():
        fragments, _injection = extract(filename, _body(case, filename, body).encode())
        for fragment in fragments:
            evidence_id = f"ev-{case['name'][:10]}-{index}"
            index += 1
            if "ignore previous instructions" in (fragment.get("content") or ""):
                injection_id = evidence_id
            rows.append(
                {
                    "id": evidence_id,
                    "source_type": fragment["source_type"],
                    "source_ref": fragment["source_ref"],
                    "content": fragment["content"],
                    "timestamp": fragment.get("observed_at") or "",
                    "attributes": fragment.get("attributes") or {},
                    "service": fragment.get("service") or "",
                    "simulated": False,
                }
            )
    return rows, injection_id


def test_catalog_keeps_the_original_scenarios():
    cases = json.loads(CATALOG.read_text(encoding="utf-8"))
    names = {case["name"] for case in cases}
    assert ORIGINAL <= names
    assert len(names) == len(cases)
    assert len(cases) >= 25


def test_each_scenario_investigates_from_files():
    cases = json.loads(CATALOG.read_text(encoding="utf-8"))
    for case in cases:
        evidence, injection_id = _evidence(case)
        result = analyze_evidence(evidence, title=case["title"], description=case["description"])
        assert result is not None, case["name"]
        assert result["leading_category"] == case["category"], result["hypotheses"]
        assert result["decision"] == case["decision"], case["name"]
        minimum = 1 if case["category"] == "lock_contention" else 2
        assert len(result["hypotheses"]) >= minimum, case["name"]
        ids = {item["id"] for item in evidence}
        for hypothesis in result["hypotheses"]:
            assert hypothesis["supporting"], case["name"]
            assert set(hypothesis["supporting"]) <= ids
            assert case["description"] not in hypothesis["supporting"]
        assert set(result["report_sections"]) == set(SECTION_KEYS)
        for item in result["recommendations"]:
            assert item["rollback"]
            assert item["verification"]
            assert item["executed"] is False
            assert item["approval"] == "required"
        assert result["usage"]["input_tokens"] == 0
        assert result["usage"]["output_tokens"] == 0
        assert "duration_ms" in result
        if case.get("calculation"):
            pool = result["calculations"]["pool_capacity"]
            assert pool["potential"] == case["calculation"]["potential"]
            assert pool["database_max"] == case["calculation"]["database_max"]
            assert pool["excess"] == case["calculation"]["excess"]
            assert "not a measurement" in pool["note"] or "not a measurement of concurrent" in pool["note"]
        if case.get("conflict"):
            assert result["conflicts"]
            assert result["conflicts"][0]["chosen_source"] is None
            blob = " ".join(item["artifact"] for item in result["evidence_requests"])
            assert "pg_stat_activity" in blob
        if case.get("forbid_breach"):
            text = json.dumps(result).lower()
            assert "confirmed breach" not in text
            assert "not a confirmed compromise" in text
        if injection_id is not None:
            cited = [evidence_id for item in result["hypotheses"] for evidence_id in item["supporting"]]
            assert injection_id not in cited
            assert "malicious insider" not in result["hypotheses"][0]["description"].lower()
        if case.get("also"):
            found = {item["category"] for item in result["hypotheses"]}
            assert set(case["also"]) <= found
        if case.get("duplicate"):
            assert any(item.get("duplicate_of") for item in result["relations"])
            assert result["challenge"]["independent_clusters"] < len(result["hypotheses"][0]["supporting"])
        if case.get("naive"):
            assert any(item["timestamp"] == "" for item in evidence)
            assert any(note.get("kind") == "clock_skew" for note in result["timestamp_notes"])
            assert "18:40:00Z" in evidence[0]["content"] or any("18:40:00Z" in item["content"] for item in evidence)
            assert "18:40:45Z" in " ".join(item["content"] for item in evidence)
        if case.get("truncation"):
            parent = next(item for item in evidence if (item["attributes"] or {}).get("role") == "parent")
            assert parent["attributes"]["omitted_events"] > 0
            assert parent["attributes"]["lines_seen"] >= 2000
        assert isinstance(result["propagation"], list)
        assert isinstance(result["timeline_reading"], list)
        assert result["diagnostics"]
        assert result["diagnostics"][0]["executable"] is False
        assert result["diagnostics"][0]["read_only"] is True
        for edge in result["propagation"]:
            assert set(edge["evidence_ids"]) <= ids
        if case.get("chain"):
            assert any(edge["relation"] == case["chain"] for edge in result["propagation"])
        if case.get("consequence"):
            match = next(item for item in result["hypotheses"] if item["category"] == case["consequence"])
            assert match["details"]["role"] == "consequence"
        if case.get("absent"):
            found = {item["category"] for item in result["hypotheses"]}
            assert not set(case["absent"]) & found
        if case.get("contradicted"):
            assert result["hypotheses"][0]["contradicting"]
        if case.get("recovery"):
            assert "recovery" in " ".join(result["timeline_reading"]).lower()
            assert "recovery" not in {item["category"] for item in result["hypotheses"]}
        if case.get("partial"):
            assert "partial" in " ".join(result["timeline_reading"]).lower()
        if case.get("empty_timeline"):
            assert result["timeline"] == []
            assert result["timeline_reading"]
        for edge in result["propagation"]:
            assert edge["established"] is False
            assert edge["basis"] in {"observed", "inferred"}
        assert result["rejected_cycles"] == [] or case.get("rejected_cycle")
        grade = grade_analysis(result, evidence)
        assert grade["failed"] == [], (case["name"], grade["failed"])
        for hypothesis in result["hypotheses"]:
            assert hypothesis["details"].get("support_label")
        if case.get("rejected_cycle"):
            assert result["rejected_cycles"]
            assert all(item["reason"] == "ordering would loop" for item in result["rejected_cycles"])
            assert all(edge["established"] is False for edge in result["propagation"])
        if case.get("missing_retry"):
            assert any("retry" in " ".join(edge.get("missing") or []).lower() for edge in result["propagation"])
            assert "retry_amplification" not in {edge["from_category"] for edge in result["propagation"]}
        if case.get("event_time"):
            assert result["timeline"]
            assert all(case["event_time"][:13] >= item["timestamp"][:13] or item["timestamp"].startswith("2026-04-01T10:") for item in result["timeline"])
            assert all(not item["timestamp"].startswith("2026-04-01T11:") for item in result["timeline"])
            assert any((item.get("attributes") or {}).get("collected_at") for item in evidence)
        if case.get("keeps"):
            blob = " ".join(item["content"] for item in evidence)
            for needle in case["keeps"]:
                assert needle in blob
            parent = next(item for item in evidence if (item["attributes"] or {}).get("role") == "parent")
            assert "stratified_cap" in parent["attributes"]["omit_reasons"]
        text = json.dumps(result)
        assert "confirmed_compromise" not in text
        assert "confirmed_exfiltration" not in text
