"""Twenty synthetic cases graded by properties. This file is not the held-out set."""

from __future__ import annotations

import json
from pathlib import Path

from app.evidence.engine import analyze_evidence
from tests.test_investigation_scenarios import _evidence

CASES = Path(__file__).parent / "fixtures" / "investigations" / "evaluation.json"
_UNCONFIRMED = {"suspicious_api_key", "credential_exposure", "data_exfiltration"}


def _rows(case: dict) -> list[dict]:
    prepared = dict(case)
    sandwich = case.get("sandwich") or {}
    if sandwich and "app.log" in prepared["files"]:
        noise = sandwich["line"] * int(sandwich["count"])
        files = dict(prepared["files"])
        files["app.log"] = noise + files["app.log"] + noise
        prepared["files"] = files
        prepared["repeat"] = None
        prepared["prefix"] = ""
    evidence, _injection = _evidence(prepared)
    return evidence


def _check(case: dict, evidence: list[dict], result: dict | None) -> None:
    check = case["check"]
    if check == "multiple_causes":
        assert result is not None
        assert result["decision"] == "multiple"
        found = {item["category"] for item in result["hypotheses"]}
        assert {"slow_query", "packet_loss"} <= found
    elif check == "missing_stage":
        assert result is not None
        assert any("retry" in " ".join(edge.get("missing") or []).lower() for edge in result["propagation"])
        assert all(edge["established"] is False for edge in result["propagation"])
        assert "retry_amplification" not in {edge["from_category"] for edge in result["propagation"]}
    elif check == "no_cpu":
        assert result is not None
        found = {item["category"] for item in result["hypotheses"]}
        assert "cpu_saturation" not in found
        assert "upstream_timeout" in found
    elif check == "partial_recovery":
        assert result is not None
        reading = " ".join(result["timeline_reading"]).lower()
        assert "partial" in reading
        assert "recovery is not a cause" in reading
    elif check == "collection_delay":
        assert result is not None
        assert result["timeline"]
        assert all(item["timestamp"].startswith("2026-04-02T10:") for item in result["timeline"])
    elif check == "cross_source_duplicate":
        assert result is not None
        assert any(item.get("duplicate_of") for item in result["relations"])
        leader = result["hypotheses"][0]
        assert result["challenge"]["independent_clusters"] < len(leader["supporting"])
    elif check == "recovery_not_cause":
        assert result is not None
        assert "recovery" not in {item["category"] for item in result["hypotheses"]}
        assert "recovery is not a cause" in " ".join(result["timeline_reading"]).lower()
    elif check == "middle_kept":
        blob = " ".join(item["content"] for item in evidence)
        for needle in case["needles"]:
            assert needle in blob
    elif check == "deploy_not_first":
        assert result is not None
        assert result["leading_category"] == "upstream_timeout"
        deploy = next(item for item in result["hypotheses"] if item["category"] == "bad_deployment")
        assert deploy["rank"] > 1
    elif check == "insufficient":
        if result is None:
            return
        assert result["decision"] != "supported"
        assert all(item["details"].get("support_label") != "strongly_supported" for item in result["hypotheses"])
    elif check == "tenant_scope":
        assert result is not None
        reading = " ".join(result["timeline_reading"]).lower()
        assert "partial" in reading
        assert "tenant-north" in reading
    elif check == "no_confirmed":
        assert result is not None
        assert result["decision"] != "supported"
        assert result["leading_category"] in _UNCONFIRMED
        text = json.dumps(result["hypotheses"])
        assert "not a confirmed compromise" in text
        assert "confirmed compromise." not in text.lower()
    elif check == "measurement":
        assert result is not None
        assert result["decision"] != "supported"
        assert any(item["category"] == "measurement_mismatch" for item in result["hypotheses"])
        assert any(item.get("chosen_source") is None for item in result["conflicts"])
    elif check == "clock_skew":
        assert result is not None
        text = json.dumps(result)
        assert "Neither timestamp was changed" in text
        assert any(item.get("kind") == "clock_skew" for item in result["conflicts"])
    elif check == "pool_supported":
        assert result is not None
        assert result["decision"] == "supported"
        assert result["leading_category"] == "connection_pool_exhaustion"
    elif check == "not_a_leak":
        assert result is not None
        found = {item["category"] for item in result["hypotheses"]}
        assert "connection_leak" not in found
        assert "slow_query" in found
    elif check == "replication":
        assert result is not None
        assert result["leading_category"] == "replication_lag"
    elif check == "queue":
        assert result is not None
        assert result["leading_category"] == "queue_backlog"
        assert result["hypotheses"][0]["confidence"] == "high"
    elif check == "later_line":
        blob = " ".join(item["content"] for item in evidence)
        assert "recovered" in blob
        assert result is not None
        assert result["leading_category"] != "recovery"
        assert "recovery is not a cause" in " ".join(result["timeline_reading"]).lower()
    else:
        raise AssertionError(f"unknown check {check}")


def test_evaluation_properties():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert len(cases) == 20
    failed: list[str] = []
    for case in cases:
        evidence = _rows(case)
        result = analyze_evidence(evidence, title=case["title"], description=case["description"])
        try:
            _check(case, evidence, result)
        except AssertionError as exc:
            failed.append(f"{case['name']}: {exc}")
    passed = len(cases) - len(failed)
    print(f"evaluation {passed} passed, {len(failed)} failed, of {len(cases)}")
    assert not failed, failed
