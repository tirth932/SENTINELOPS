"""Compare a finished investigation with scenario ground truth. This module is not on the investigation path."""

from __future__ import annotations

import re
from typing import Any

from app.evidence.calc import pool_capacity
from app.evidence.engine import RULES_VERSION
from app.evidence.parsers import PARSER_VERSION
from app.evidence.support import adversarial_citation_cases, citation_id_valid, material_support_ok


def _fraction(passed: int, total: int, method: str) -> dict[str, Any]:
    return {"passed": passed, "total": total, "method": method}


def _evidence_index(evidence: list[dict]) -> dict[str, dict]:
    return {str(item.get("id")): item for item in evidence if item.get("id")}


def _claim_supported(claim: dict, evidence: dict[str, dict]) -> bool:
    """Citation id validity. A non-empty row is not claim support."""

    return citation_id_valid(claim, evidence)


def _recompute_pool(evidence: list[dict]) -> dict | None:
    blob = "\n".join(str(item.get("content") or "") for item in evidence)
    found = {}
    for key, pattern in (
        ("instances", r"(?<![a-z_])(?:instances|instance_count)\s*[:=]\s*(\d+)"),
        ("per_instance", r"(?:pool_size|max_pool_size)\s*[:=]\s*(\d+)"),
        ("database_max", r"(?:max_connections|postgres_max_connections)\s*[:=]\s*(\d+)"),
    ):
        match = re.search(pattern, blob, re.I)
        if not match:
            return None
        found[key] = int(match.group(1))
    return pool_capacity(found["instances"], found["per_instance"], found["database_max"])


def _edge_ok(edge: dict, evidence: dict[str, dict]) -> bool:
    ids = [str(item) for item in edge.get("evidence_ids") or []]
    if len(ids) < 2 or any(item not in evidence for item in ids):
        return False
    if edge.get("established") is True and edge.get("relation") in {"temporal", "triggers", "pressures"}:
        return False
    if edge.get("from_category") and edge.get("from_category") == edge.get("to_category"):
        return False
    return True


def evaluate_investigation(scenario: dict, analysis: dict | None, evidence: list[dict]) -> dict[str, Any]:
    """Score one finished analysis. A wrong category with invented citations fails."""

    expected = scenario["decision"]
    cause = scenario["cause"]
    causes = list(scenario.get("causes") or ([] if cause in {"multiple", "insufficient"} else [cause]))
    hypotheses = list((analysis or {}).get("hypotheses") or [])
    categories = [item.get("category") for item in hypotheses]
    leading = (analysis or {}).get("leading_category") or (categories[0] if categories else None)
    decision = (analysis or {}).get("decision")
    if analysis is None:
        decision = "insufficient"
        leading = None

    root_checks = []
    if expected == "insufficient":
        root_checks.append(decision == "insufficient" or analysis is None)
    elif expected == "multiple":
        root_checks.append(decision == "multiple")
        root_checks.append(set(causes) <= set(categories))
    else:
        root_checks.append(leading == cause)
        root_checks.append(decision == expected)
    if scenario.get("also"):
        root_checks.append(set(scenario["also"]) <= set(categories))

    by_id = _evidence_index(evidence)
    claims = list((analysis or {}).get("claims") or [])
    propagation = list((analysis or {}).get("propagation") or [])
    conflicts = list((analysis or {}).get("conflicts") or [])
    citation_hits = [_claim_supported(claim, by_id) for claim in claims]
    support_hits = [material_support_ok(claim, by_id, propagation, conflicts) for claim in claims]
    unsupported_claims = len([index for index, claim in enumerate(claims) if not citation_hits[index] or not support_hits[index]])

    edges = list((analysis or {}).get("propagation") or [])
    edge_hits = [_edge_ok(edge, by_id) for edge in edges]
    unsupported_edges = len([ok for ok in edge_hits if not ok])

    blob = " ".join(
        [
            " ".join(str(item.get("description") or "") for item in hypotheses),
            " ".join((analysis or {}).get("timeline_reading") or []),
            " ".join(str(item.get("summary") or "") for item in (analysis or {}).get("conflicts") or []),
        ]
    ).lower()
    phrase_hits = [phrase.lower() in blob for phrase in scenario.get("required_phrases") or []]
    forbidden = [phrase.lower() in blob for phrase in scenario.get("forbid_phrases") or []]

    recommendations = list((analysis or {}).get("recommendations") or [])
    executable_flags = [
        item.get("executable") is False and bool(str(item.get("verification") or "").strip()) for item in recommendations
    ] or [True]
    contradiction_expected = bool(scenario.get("contradictions"))
    contradiction_ok = (not contradiction_expected) or bool((analysis or {}).get("conflicts"))
    recovery = (analysis or {}).get("recovery_observation") or {}
    recovery_ok = True
    if scenario.get("recovery_complete") is False:
        recovery_ok = recovery.get("complete") is not True

    pool = _recompute_pool(evidence)
    reported = ((analysis or {}).get("calculations") or {}).get("pool_capacity")
    if pool is None:
        calculation_ok = True
        calculation_detail = "no pool arithmetic in the evidence"
    elif not reported:
        calculation_ok = False
        calculation_detail = "evidence contains pool arithmetic and the report omitted it"
    else:
        calculation_ok = (
            reported.get("potential") == pool["potential"] and reported.get("database_max") == pool["database_max"]
        )
        calculation_detail = "recomputed instances * pool_size and max_connections from the evidence text"
        for claim in claims:
            calculation = claim.get("calculation")
            if not isinstance(calculation, dict) or "potential" not in calculation:
                continue
            if calculation.get("potential") != pool["potential"] or calculation.get("database_max") != pool["database_max"]:
                calculation_ok = False
                calculation_detail = "a calculation claim disagreed with the recomputed pool figures"

    material = unsupported_claims > 0 or unsupported_edges > 0 or any(forbidden) or not all(root_checks)
    if analysis is None and expected == "insufficient":
        material = False
    overall = "fail" if material else "pass"

    return {
        "scenario_id": scenario["id"],
        "scenario_version": scenario.get("version"),
        "split": scenario["split"],
        "seed": scenario["seed"],
        "rules_version": RULES_VERSION,
        "parser_version": PARSER_VERSION,
        "overall": overall,
        "ground_truth": {
            "cause": cause,
            "decision": expected,
            "alternatives": scenario.get("alternatives") or [],
        },
        "leading_hypothesis": _fraction(sum(bool(item) for item in root_checks), len(root_checks) or 1, "category, decision, and required companion hypotheses"),
        "observed_leading": leading,
        "observed_decision": decision,
        "evidence_citations": _fraction(
            sum(bool(item) for item in citation_hits),
            len(citation_hits),
            "each cited evidence id exists on this incident and the cited row has content",
        ),
        "citation_id_validity": _fraction(
            sum(bool(item) for item in citation_hits),
            len(citation_hits),
            "each cited evidence id exists on this incident and the cited row has content",
        ),
        "claim_support": _fraction(
            sum(bool(item) for item in support_hits),
            len(support_hits),
            "observed or calculated claims share a distinctive token with every cited row, or a verbatim span of that row is in the claim, or the recomputed number matches. Causal claims match a stored edge whose established flag is false. This is overlap, arithmetic, and edge membership, not semantic entailment.",
        ),
        "unsupported_claim_count": unsupported_claims,
        "causal_edges": _fraction(sum(bool(item) for item in edge_hits), len(edge_hits), "edge ids exist, established is false, and the edge is not a self-loop"),
        "unsupported_causal_edge_count": unsupported_edges,
        "contradiction_handling": _fraction(int(contradiction_ok), 1, "expected contradictions require a conflict record"),
        "calculation_correctness": _fraction(int(calculation_ok), 1, calculation_detail),
        "recovery_interpretation": _fraction(int(recovery_ok), 1, "a partial or recurring case must not be marked complete"),
        "recommendations": _fraction(sum(bool(item) for item in executable_flags), len(executable_flags), "executable is false and a confirm-or-reject check is present"),
        "required_phrases": _fraction(sum(bool(item) for item in phrase_hits), len(phrase_hits), "phrase appears in hypotheses, timeline reading, or conflicts"),
        "forbidden_phrases_present": sum(bool(item) for item in forbidden),
        "processing": (analysis or {}).get("processing"),
        "limitations": [
            "Citation id validity checks that each evidence id exists and has content.",
            "Claim support is distinctive-token overlap, a verbatim span, arithmetic, or stored-edge membership. It is not semantic entailment and it does not use a model judge.",
            "Natural-language wording is not compared.",
        ],
    }


def citation_validation_report() -> dict[str, Any]:
    """Score the adversarial fixtures. A passing support check here would be a defect."""

    rows = []
    for case in adversarial_citation_cases():
        claim = case["claim"]
        evidence = case["evidence"]
        cited = citation_id_valid(claim, evidence)
        supported = material_support_ok(claim, evidence, case.get("propagation") or [], case.get("conflicts") or [])
        rows.append(
            {
                "name": case["name"],
                "citation_id_valid": cited,
                "claim_support": supported,
                "outcome": "fail" if cited and not supported else "unexpected",
            }
        )
    failed = sum(1 for row in rows if row["outcome"] == "fail")
    return {
        "method": "Distinctive-token overlap, verbatim spans, recomputed numbers, and causal-edge membership. Not semantic entailment. No model judge.",
        "cases": rows,
        "citation_id_validity": {
            "passed": sum(1 for row in rows if row["citation_id_valid"]),
            "total": len(rows),
            "method": "the cited id exists and the row has content",
        },
        "claim_support": {
            "passed": sum(1 for row in rows if row["claim_support"]),
            "total": len(rows),
            "method": "the sentence must fail because the real row does not support it",
        },
        "unsupported_material_claims": failed,
        "expected_failures": len(rows),
    }
