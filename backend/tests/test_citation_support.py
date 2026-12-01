"""A real evidence id is not enough. The sentence has to be carried by that row."""

from __future__ import annotations

from scenarios.evaluate import citation_validation_report, evaluate_investigation


def test_a_real_evidence_id_does_not_support_an_unrelated_sentence():
    report = citation_validation_report()
    assert report["expected_failures"] == 8
    assert report["citation_id_validity"]["passed"] == 8
    assert report["claim_support"]["passed"] == 0
    names = {row["name"] for row in report["cases"]}
    assert names == {
        "unrelated",
        "partial",
        "contradictory",
        "cross_service",
        "temporally_inconsistent",
        "duplicated",
        "exaggerated_cause",
        "recommendation_as_fact",
    }
    assert all(row["outcome"] == "fail" for row in report["cases"])
    assert "semantic entailment" in report["method"]
    assert "not semantic entailment" in report["method"].lower() or "Not semantic" in report["method"]


def test_matching_category_still_fails_when_a_material_claim_is_unsupported():
    scenario = {
        "id": "citation-fixture",
        "version": "8.1.0",
        "split": "development",
        "seed": 1,
        "decision": "supported",
        "cause": "connection_pool_exhaustion",
        "required_phrases": [],
        "forbid_phrases": [],
    }
    evidence = [
        {
            "id": "ev-1",
            "content": "2026-04-12T10:18:04Z ERROR checkout FATAL: sorry, too many clients already",
        }
    ]
    analysis = {
        "hypotheses": [{"category": "connection_pool_exhaustion", "description": "The pool is exhausted."}],
        "leading_category": "connection_pool_exhaustion",
        "decision": "supported",
        "claims": [
            {
                "claim_id": "cl-bad",
                "claim_type": "root_cause",
                "text": "The disk filled completely and no space remained on the volume.",
                "evidence_ids": ["ev-1"],
                "support": "observed",
                "contradicting_ids": [],
            }
        ],
        "propagation": [],
        "conflicts": [],
        "recommendations": [],
    }
    scored = evaluate_investigation(scenario, analysis, evidence)
    assert scored["overall"] == "fail"
    assert scored["observed_leading"] == "connection_pool_exhaustion"
    assert scored["unsupported_claim_count"] == 1
    assert scored["citation_id_validity"]["passed"] == 1
    assert scored["claim_support"]["passed"] == 0
