"""Scenario generation, isolation, and deterministic investigation quality."""

from __future__ import annotations

import json

from scenarios.catalog import all_scenarios, development_scenarios, heldout_scenarios
from scenarios.evaluate import evaluate_investigation
from scenarios.materialize import assert_isolated, evidence_files
from scenarios.offline import analyze_scenario


def test_catalog_has_the_required_split():
    assert len(development_scenarios()) >= 15
    assert len(heldout_scenarios()) >= 8
    assert len({item["id"] for item in all_scenarios()}) == len(all_scenarios())


def test_ground_truth_is_not_in_the_evidence():
    for scenario in all_scenarios():
        assert_isolated(scenario)


def test_generation_is_stable():
    first = evidence_files(development_scenarios()[0])
    second = evidence_files(development_scenarios()[0])
    assert first == second


def test_development_scenarios_match_ground_truth():
    failures = []
    for scenario in development_scenarios():
        analysis, evidence = analyze_scenario(scenario)
        report = evaluate_investigation(scenario, analysis, evidence)
        if report["overall"] != "pass":
            failures.append(
                {
                    "id": scenario["id"],
                    "leading": report["observed_leading"],
                    "decision": report["observed_decision"],
                    "phrases": report["required_phrases"],
                    "claims": report["unsupported_claim_count"],
                    "edges": report["unsupported_causal_edge_count"],
                    "forbidden": report["forbidden_phrases_present"],
                    "calc": report["calculation_correctness"],
                    "recovery": report["recovery_interpretation"],
                    "root": report["leading_hypothesis"],
                }
            )
    assert failures == [], json.dumps(failures, indent=2)


def test_heldout_scenarios_are_scored_without_being_edited_for_the_score():
    """Record every held-out result. A failure stays a failure."""

    reports = []
    for scenario in heldout_scenarios():
        analysis, evidence = analyze_scenario(scenario)
        reports.append(evaluate_investigation(scenario, analysis, evidence))
    assert len(reports) >= 8
    assert all(item["split"] == "heldout" for item in reports)
    failed = [item["scenario_id"] for item in reports if item["overall"] != "pass"]
    assert failed == []
