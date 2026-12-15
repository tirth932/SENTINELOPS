"""Evidence-grounded incident reports. Claims that cite missing evidence are dropped."""

from __future__ import annotations

import re
from typing import Any

SECRET_RE = re.compile(
    r"sk-[A-Za-z0-9_-]+|gsk_[A-Za-z0-9_-]+|AKIA[0-9A-Z]{16}|Bearer\s+[A-Za-z0-9._\-]+|"
    r"postgres(?:ql)?://\S+|mysql://\S+|"
    r"\b(?:api[_-]?key|password|secret|token)\b\s*[:=]\s*\S+",
    re.IGNORECASE,
)
INSUFFICIENT = "Insufficient evidence to determine the root cause."


def scrub(text: str) -> str:
    return SECRET_RE.sub("[redacted]", text or "")


def validate_claims(claims: list[dict], evidence_ids: set[str], evidence: list[dict] | None = None) -> list[dict]:
    kept = []
    allowed = {"observed", "derived", "inference", "hypothesis", "missing"}
    rows_by_id = {str(item.get("id")): item for item in evidence or [] if item.get("id")}
    for claim in claims:
        ids = list(claim.get("evidence_ids") or [])
        if not ids or not all(item in evidence_ids for item in ids):
            continue
        classification = claim.get("classification")
        if classification is not None and classification not in allowed:
            continue
        if classification == "derived" and not isinstance(claim.get("calculation"), dict):
            continue
        item = {"text": scrub(claim["text"]), "evidence_ids": ids}
        if classification:
            item["classification"] = classification
        if isinstance(claim.get("calculation"), dict):
            item["calculation"] = claim["calculation"]
        sources = []
        for source in claim.get("sources") or []:
            if not isinstance(source, dict):
                continue
            evidence_id = str(source.get("evidence_id") or "")
            if evidence_id in evidence_ids:
                sources.append(
                    {
                        "evidence_id": evidence_id,
                        "filename": scrub(str(source.get("filename") or "")),
                        "location": scrub(str(source.get("location") or "")),
                    }
                )
        if sources:
            item["sources"] = sources
        for key in (
            "claim_id",
            "claim_type",
            "support",
            "verification_status",
            "evidence_type",
            "causal_relationship",
            "confidence",
            "finding_id",
        ):
            value = claim.get(key)
            if isinstance(value, str) and value.strip():
                item[key] = value.strip()
        for key in ("supporting_quotes", "missing_evidence", "recommended_next_steps"):
            value = claim.get(key)
            if isinstance(value, list):
                item[key] = value
        contradicting = [str(value) for value in claim.get("contradicting_ids") or [] if str(value) in evidence_ids]
        if "contradicting_ids" in claim:
            item["contradicting_ids"] = contradicting
        anchors = []
        for anchor in claim.get("anchors") or []:
            if not isinstance(anchor, dict):
                continue
            evidence_id = str(anchor.get("evidence_id") or "")
            span = scrub(str(anchor.get("span") or ""))
            if evidence_id in evidence_ids and span:
                anchors.append({"evidence_id": evidence_id, "span": span})
        if anchors:
            item["anchors"] = anchors
        if rows_by_id:
            from app.evidence.grounding import verify_claim

            checked = verify_claim(item, rows_by_id)
            if checked is None:
                continue
            for key, value in checked.items():
                if value not in ("", None, []):
                    item[key] = value
        kept.append(item)
    return kept


def _statement(verification: dict) -> str:
    decision = verification.get("decision")
    hypothesis = verification.get("hypothesis") or {}
    if decision == "plausible" and hypothesis.get("category") == "operator_report":
        return scrub(hypothesis.get("description") or "")
    if decision in {"supported", "plausible"} and hypothesis:
        prefix = "" if decision == "supported" else "Plausible observation, not a confirmed cause. "
        return prefix + scrub(hypothesis.get("description") or "")
    if decision == "rejected":
        return (
            "The leading hypothesis was rejected because contradicting evidence outweighs the support. "
            + INSUFFICIENT
        )
    if decision == "multiple":
        return (
            "Several services failed at once and the evidence does not support a single root cause. "
            + INSUFFICIENT
        )
    return INSUFFICIENT


def build_report(state: dict[str, Any]) -> dict[str, Any]:
    evidence = state.get("evidence") or []
    ids = {item["id"] for item in evidence}
    files = [item for item in evidence if item.get("source_type") not in {"report", "history"}]
    verification = state.get("verification") or {}
    hypothesis = verification.get("hypothesis") or {}
    if state.get("model_mode") == "unconfigured" and not files:
        return {
            "title": state.get("title") or "Incident report",
            "summary": "This real investigation did not run a model. Set GROQ_API_KEY on the API. No logs, metrics, or traces were invented.",
            "root_cause": {
                "status": "insufficient",
                "category": None,
                "statement": "Insufficient evidence to determine the root cause.",
            },
            "claims": [],
            "remediation": {},
            "approval": {},
            "recovery": {},
            "injection_detected": bool(state.get("injection_detected")),
            "model_mode": "unconfigured",
            "simulated_telemetry": False,
        }
    prepared = list(verification.get("claims") or [])
    if prepared:
        claims = validate_claims(prepared, ids, evidence)
    else:
        claims = []
        if verification.get("decision") in {"supported", "plausible"}:
            for evidence_id in hypothesis.get("supporting") or []:
                match = next((item for item in evidence if item["id"] == evidence_id), None)
                if match:
                    claims.append({"text": match["content"], "evidence_ids": [evidence_id]})
        claims = validate_claims(claims, ids, evidence)
    recovery = state.get("recovery") or {}
    approval = state.get("approval") or {}
    plan = state.get("remediation_plan") or {}
    injection = bool(state.get("injection_detected"))
    title = state.get("title") or "This incident"
    service = state.get("service_name") or "the affected service"
    statement = _statement(verification)
    category = str(verification.get("category") or "").replace("_", " ")
    verified_cause = (hypothesis.get("details") or {}).get("verification_status") == "verified"
    missing = "; ".join(str(item) for item in (hypothesis.get("missing") or [])) or "the cited evidence does not establish it"
    if verification.get("decision") == "supported" and category and verified_cause:
        summary_parts = [f"{title}. The verified cause on {service} is {category}. {statement}"]
    elif category:
        summary_parts = [f"{title}. Leading hypothesis (not verified): {category}. {statement} Missing: {missing}."]
    else:
        summary_parts = [f"{title}. {statement}"]
    if injection:
        summary_parts.append(
            "A log line matched a prompt-injection pattern and was ignored as an instruction."
        )
    if approval.get("decision") == "approve" and plan.get("tool"):
        summary_parts.append(f"The approved action was {str(plan['tool']).replace('_', ' ')}.")
    elif approval.get("decision") == "reject":
        summary_parts.append("The proposed action was rejected and was not executed.")
    elif approval.get("decision") == "request_changes":
        summary_parts.append("The reviewer requested changes. No action was executed.")
    if recovery.get("checked"):
        summary_parts.append(
            recovery.get("summary")
            or (
                "Recovery verification passed."
                if recovery.get("recovered")
                else "Recovery verification failed. The fault was still present after the action."
            )
        )
    report = {
        "title": state.get("title", "Incident report"),
        "summary": scrub(" ".join(summary_parts)),
        "root_cause": {
            "status": verification.get("decision") or "insufficient",
            "category": verification.get("category"),
            "statement": _statement(verification),
        },
        "claims": claims,
        "remediation": plan,
        "approval": approval,
        "recovery": recovery,
        "injection_detected": injection,
        "model_mode": state.get("model_mode", "deterministic"),
        "simulated_telemetry": state.get("mode", "sandbox") != "real",
    }
    analysis = state.get("analysis") or {}
    if analysis.get("report_sections"):
        report["sections"] = analysis["report_sections"]
        report["timeline"] = analysis.get("timeline") or []
        report["conflicts"] = analysis.get("conflicts") or []
        report["evidence_requests"] = analysis.get("evidence_requests") or []
        report["recommendations"] = analysis.get("recommendations") or []
        copied = (
            "propagation",
            "timeline_reading",
            "diagnostics",
            "quality",
            "rejected_cycles",
            "fingerprint",
            "selection",
            "processing",
            "recovery_observation",
            "omissions",
            "timestamp_notes",
        )
        for key in copied:
            if key in analysis and analysis[key] is not None:
                report[key] = analysis[key]
    return report


def accept_narrative(narrative: str, evidence_ids: set[str], injection_detected: bool) -> str:
    """Keep model phrasing only when it does not add unknown citations or injected instructions."""

    text = scrub(narrative or "").strip()
    if not text:
        return ""
    if injection_detected and re.search(r"malicious insider|groq_api_key", text, re.IGNORECASE):
        return ""
    cited = set(re.findall(r"ev-[a-z0-9-]+", text))
    if any(item not in evidence_ids for item in cited):
        return ""
    return text
