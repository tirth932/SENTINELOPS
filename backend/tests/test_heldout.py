"""Property checks for incidents that are not in the regression catalog.

These cases are not used to choose a category by name. A pass here is not a
claim about production incidents outside this file.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.evidence.engine import analyze_evidence
from tests.test_investigation_scenarios import _evidence

HELD = Path(__file__).parent / "fixtures" / "investigations" / "heldout.json"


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


def test_heldout_properties_hold_without_name_branches():
    cases = json.loads(HELD.read_text(encoding="utf-8"))
    passed = 0
    for case in cases:
        evidence = _rows(case)
        result = analyze_evidence(evidence, title=case["title"], description=case["description"])
        check = case["check"]
        if check == "multiple_causes":
            assert result is not None, case["name"]
            assert result["decision"] == "multiple", case["name"]
            found = {item["category"] for item in result["hypotheses"]}
            assert {"slow_query", "packet_loss"} <= found
            slow = next(item for item in result["hypotheses"] if item["category"] == "slow_query")
            packets = next(item for item in result["hypotheses"] if item["category"] == "packet_loss")
            assert not set(slow["supporting"]) & set(packets["supporting"])
        elif check == "missing_stage":
            assert result is not None, case["name"]
            assert any("retry" in " ".join(edge.get("missing") or []).lower() for edge in result["propagation"])
            assert all(edge["established"] is False for edge in result["propagation"])
            assert "retry_amplification" not in {edge["from_category"] for edge in result["propagation"]}
        elif check == "no_cpu":
            assert result is not None, case["name"]
            found = {item["category"] for item in result["hypotheses"]}
            assert "cpu_saturation" not in found
            assert "upstream_timeout" in found
        elif check == "partial_recovery":
            assert result is not None, case["name"]
            reading = " ".join(result["timeline_reading"]).lower()
            assert "partial" in reading
            assert "recovery is not a cause" in reading
            assert "every host" not in reading
            assert "global" not in reading
        elif check == "instance_kept":
            assert result is not None, case["name"]
            blob = " ".join(item["content"] for item in evidence)
            assert "checkout-3" in blob
            assert "cpu_percent" in blob
            assert "cpu_saturation" not in {item["category"] for item in result["hypotheses"]}
        elif check == "collection_delay":
            assert result is not None, case["name"]
            assert result["timeline"]
            assert all(item["timestamp"].startswith("2026-04-01T10:") for item in result["timeline"])
            assert any((item.get("attributes") or {}).get("collected_at") for item in evidence)
        elif check == "cross_source_duplicate":
            assert result is not None, case["name"]
            assert any(item.get("duplicate_of") for item in result["relations"])
            leader = result["hypotheses"][0]
            assert result["challenge"]["independent_clusters"] < len(leader["supporting"])
        elif check == "recovery_not_cause":
            assert result is not None, case["name"]
            assert "recovery" not in {item["category"] for item in result["hypotheses"]}
            assert "recovery is not a cause" in " ".join(result["timeline_reading"]).lower()
            assert result["leading_category"] == "redis_connection_failure"
        elif check == "middle_kept":
            blob = " ".join(item["content"] for item in evidence)
            for needle in case["needles"]:
                assert needle in blob, case["name"]
        elif check == "deploy_not_first":
            assert result is not None, case["name"]
            assert result["leading_category"] == "upstream_timeout"
            deploy = next(item for item in result["hypotheses"] if item["category"] == "bad_deployment")
            assert deploy["rank"] > 1
        elif check == "insufficient":
            if result is None:
                passed += 1
                continue
            assert result["decision"] != "supported"
            assert all(item["details"].get("support_label") != "strongly_supported" for item in result["hypotheses"])
        elif check == "tenant_scope":
            assert result is not None, case["name"]
            reading = " ".join(result["timeline_reading"]).lower()
            assert "partial" in reading
            assert "tenant-a" in reading
            assert "every host" not in reading
        else:
            raise AssertionError(f"unknown check {check}")
        passed += 1
    assert passed == len(cases) == 12
