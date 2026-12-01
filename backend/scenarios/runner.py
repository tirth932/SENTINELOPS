"""Drive the real HTTP workflow. Ground truth is read only after the run finishes."""

from __future__ import annotations

import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from scenarios.catalog import by_id
from scenarios.evaluate import evaluate_investigation
from scenarios.materialize import evidence_files, public_text, write_scenario
from scenarios.offline import evidence_for
from scenarios.transforms import EXPECT_CHANGE, TRANSFORMS

_TERMINAL = {
    "completed",
    "failed",
    "cancelled",
    "partially_completed",
    "root_cause_identified",
    "needs_evidence",
    "escalated",
    "resolved",
}
_REPO = Path(__file__).resolve().parents[2]


def _headers(payload: dict, client: httpx.Client) -> dict[str, str]:
    csrf = payload["csrf_token"]
    return {"x-csrf-token": csrf}


def _worker_tail() -> str:
    try:
        result = subprocess.run(
            ["docker", "compose", "logs", "--tail", "40", "worker"],
            cwd=_REPO,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"worker log unavailable: {exc.__class__.__name__}"
    text = ((result.stdout or "") + "\n" + (result.stderr or ""))[-2500:]
    kept = []
    for line in text.splitlines():
        lowered = line.lower()
        if "password" in lowered or "api_key" in lowered or "authorization" in lowered:
            continue
        kept.append(line)
    return "\n".join(kept)


def _attachment_counts(payload: dict) -> dict[str, int]:
    rows = payload.get("attachments") or []
    counts = {"total": len(rows), "ready": 0, "failed": 0, "other": 0}
    for item in rows:
        status = item.get("status")
        if status == "ready":
            counts["ready"] += 1
        elif status == "failed":
            counts["failed"] += 1
        else:
            counts["other"] += 1
    return counts


def _failure(
    scenario: dict,
    started: float,
    reason: str,
    *,
    incident_id: str = "",
    payload: dict | None = None,
    run_id: str = "",
) -> dict[str, Any]:
    body = payload or {}
    run = body.get("run") or {}
    return {
        "scenario_id": scenario.get("id"),
        "scenario_version": scenario.get("version"),
        "overall": "fail",
        "outcome": "fail",
        "failure_reason": reason,
        "observed_leading": None,
        "observed_decision": None,
        "unsupported_claim_count": None,
        "http": {
            "incident_id": incident_id,
            "run_id": run_id or (run.get("id") or ""),
            "run_status": run.get("status"),
            "attachment_counts": _attachment_counts(body),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "worker_log_tail": _worker_tail(),
        },
    }


def run_http(
    scenario_id: str,
    *,
    base_url: str,
    timeout_seconds: float = 180,
    workdir: Path | None = None,
    files: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Register, upload, investigate, ask one follow-up, then score.

    A timeout or an HTTP error becomes a failure record. The caller continues.
    """

    scenario = by_id(scenario_id)
    if workdir is not None:
        write_scenario(scenario, workdir)
    started = time.perf_counter()
    stamp = uuid.uuid4().hex[:10]
    public = public_text(scenario)
    uploads = files if files is not None else evidence_files(scenario)
    incident_id = ""
    payload: dict[str, Any] = {}
    run_id = ""
    try:
        with httpx.Client(base_url=base_url, timeout=30) as client:
            registered = client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"lab-{stamp}@example.com",
                    "name": "Scenario Lab",
                    "password": "Scenario-Lab-Pass-2026",
                },
            )
            registered.raise_for_status()
            headers = _headers(registered.json(), client)
            created = client.post("/api/v1/incidents", json=public, headers=headers)
            created.raise_for_status()
            incident_id = created.json()["id"]
            for name, body in uploads.items():
                uploaded = client.post(
                    f"/api/v1/incidents/{incident_id}/attachments",
                    headers=headers,
                    files={"file": (name, body.encode(), "text/plain")},
                )
                uploaded.raise_for_status()
            deadline = time.perf_counter() + timeout_seconds
            statuses: list[str] = []
            while time.perf_counter() < deadline:
                detail = client.get(f"/api/v1/incidents/{incident_id}", headers=headers)
                detail.raise_for_status()
                payload = detail.json()
                statuses = [item["status"] for item in payload.get("attachments") or []]
                if statuses and all(item in {"ready", "failed"} for item in statuses):
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError(f"attachment processing did not finish: {statuses}")
            deadline = time.perf_counter() + timeout_seconds
            started_run = client.post(f"/api/v1/incidents/{incident_id}/investigations", headers=headers)
            started_run.raise_for_status()
            run_id = str(started_run.json().get("run_id") or "")
            while time.perf_counter() < deadline:
                detail = client.get(f"/api/v1/incidents/{incident_id}", headers=headers)
                detail.raise_for_status()
                payload = detail.json()
                status = (payload.get("run") or {}).get("status")
                if status in _TERMINAL:
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError(f"investigation did not finish: {(payload.get('run') or {}).get('status')}")
            follow = client.post(
                f"/api/v1/incidents/{incident_id}/questions",
                headers=headers,
                json={"question": "What evidence is still missing?"},
            )
            follow_status = follow.status_code
        evidence = payload.get("evidence") or []
        analysis = _analysis_from_payload(payload)
        report = evaluate_investigation(scenario, analysis, evidence)
        run = payload.get("run") or {}
        report["http"] = {
            "incident_id": incident_id,
            "run_id": run.get("id") or run_id,
            "run_status": run.get("status"),
            "report_status": payload.get("report_status"),
            "follow_up_status": follow_status,
            "attachment_counts": _attachment_counts(payload),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }
        report["factual"] = _factual(payload)
        report["outcome"] = report["overall"]
        report["failure_reason"] = "" if report["overall"] == "pass" else "evaluation failed"
        if report["overall"] != "pass":
            report["http"]["worker_log_tail"] = _worker_tail()
        return report
    except Exception as exc:  # noqa: BLE001 — one scenario must not stop the suite
        reason = f"{exc.__class__.__name__}: {exc}"
        return _failure(scenario, started, reason, incident_id=incident_id, payload=payload, run_id=run_id)


def _analysis_from_payload(payload: dict) -> dict | None:
    report = payload.get("report") or {}
    hypotheses = payload.get("hypotheses") or []
    if not hypotheses and not report:
        return None
    leading = hypotheses[0]["category"] if hypotheses else (report.get("root_cause") or {}).get("category")
    decision = (report.get("root_cause") or {}).get("status") or "insufficient"
    return {
        "hypotheses": hypotheses,
        "leading_category": leading,
        "decision": decision,
        "claims": report.get("claims") or [],
        "propagation": report.get("propagation") or [],
        "conflicts": report.get("conflicts") or [],
        "recommendations": report.get("recommendations") or [],
        "calculations": _calculations(report.get("claims") or []),
        "timeline_reading": report.get("timeline_reading") or [],
        "processing": report.get("processing"),
        "recovery_observation": report.get("recovery_observation") or {},
    }


def _calculations(claims: list[dict]) -> dict:
    for claim in claims:
        calculation = claim.get("calculation")
        if isinstance(calculation, dict) and "potential" in calculation:
            return {"pool_capacity": calculation}
    return {}


def _factual(payload: dict) -> dict[str, Any]:
    report = payload.get("report") or {}
    hypotheses = payload.get("hypotheses") or []
    leading = hypotheses[0] if hypotheses else {}
    details = leading.get("details") or {}
    root = report.get("root_cause") or {}
    return {
        "leading_category": leading.get("category") or root.get("category"),
        "decision": root.get("status") or leading.get("status"),
        "support_label": details.get("support_label"),
        "evidence_ids": list(leading.get("supporting") or []),
        "independent_support": details.get("independent_clusters"),
        "causal_edges": [
            {
                "relation": edge.get("relation"),
                "from": edge.get("from_category"),
                "to": edge.get("to_category"),
                "established": edge.get("established"),
                "evidence_ids": edge.get("evidence_ids") or [],
            }
            for edge in report.get("propagation") or []
        ],
        "conflicts": [item.get("kind") or "measurement" for item in report.get("conflicts") or []],
        "calculations": _calculations(report.get("claims") or []),
        "recovery": report.get("recovery_observation") or {},
        "processing": report.get("processing"),
        "omissions": report.get("omissions") or [],
        "timestamp_notes": [item.get("kind") for item in report.get("timestamp_notes") or []],
    }


def _same_conclusion(left: dict, right: dict) -> bool:
    return left.get("leading_category") == right.get("leading_category") and left.get("decision") == right.get("decision")


def _skew_disclosed(factual: dict) -> bool:
    kinds = set(factual.get("conflicts") or []) | set(factual.get("timestamp_notes") or [])
    return "clock_skew" in kinds


def _limitation_visible(factual: dict) -> bool:
    processing = factual.get("processing") or {}
    if processing.get("processing_status") == "partial":
        return True
    return any(int(item.get("omitted_events") or 0) > 0 for item in factual.get("omissions") or [])


_INVARIANTS = {
    "shuffle": "Line order does not change the factual conclusion.",
    "duplicate": "A repeated line does not change the factual conclusion.",
    "harmless": "Heartbeat lines do not change the factual conclusion.",
    "noise": "Unrelated success lines do not change the factual conclusion.",
    "split": "Splitting a file does not change the factual conclusion.",
    "merge": "Merging files does not change the factual conclusion.",
    "timezone": "The same instant in another offset does not change the factual conclusion.",
    "skew": "Clock skew stays disclosed when two timestamps share a request id.",
    "remove": "Removing the critical file may change the finding.",
    "contradict": "A contradictory measurement may change the finding.",
    "late_deploy": "A deploy recorded after the failure does not become the cause.",
    "reword": "Wording changes do not change the factual conclusion.",
    "low_severity": "Relabeling the same lines does not change the factual conclusion.",
    "irrelevant_error": "An unrelated error does not replace the factual conclusion.",
    "malformed": "Malformed lines surface a processing limitation and do not replace the conclusion.",
}


def compare_transform(name: str, baseline: dict, transformed: dict) -> dict[str, Any]:
    base = baseline.get("factual") or {}
    current = transformed.get("factual") or {}
    finished = bool(current)
    changed = not _same_conclusion(base, current)
    evaluation_ok = transformed.get("overall") == "pass"
    if name in EXPECT_CHANGE:
        held = finished and changed
        detail = "the finding may change, and this run changed it"
    elif name == "skew":
        held = finished and _skew_disclosed(current) and _same_conclusion(base, current)
        detail = "clock_skew is present in conflicts or timestamp notes"
    elif name == "malformed":
        held = finished and evaluation_ok and _same_conclusion(base, current) and _limitation_visible(current)
        detail = "conclusion unchanged and a processing omission or partial status is present"
    else:
        held = (
            finished
            and evaluation_ok
            and _same_conclusion(base, current)
            and base.get("support_label") == current.get("support_label")
        )
        detail = "leading category, decision, and support label match the untransformed run"
    return {
        "transform": name,
        "scenario_id": transformed.get("scenario_id"),
        "invariant": _INVARIANTS.get(name, detail),
        "invariant_held": bool(held),
        "detail": detail,
        "conclusion_changed": changed,
        "baseline": base,
        "transformed": current,
        "evidence_ids_equal": base.get("evidence_ids") == current.get("evidence_ids"),
        "http": transformed.get("http"),
        "outcome": "pass" if held else "fail",
        "failure_reason": "" if held else (transformed.get("failure_reason") or detail),
    }


def run_transforms(base_url: str, *, timeout_seconds: float = 180) -> dict[str, Any]:
    """Upload every existing transform. The transform functions are not replaced."""

    baselines: dict[str, dict] = {}
    rows = []
    for name in TRANSFORMS:
        scenario_id = "pool-exhaustion" if name in EXPECT_CHANGE else "redis-outage"
        if scenario_id not in baselines:
            baselines[scenario_id] = run_http(scenario_id, base_url=base_url, timeout_seconds=timeout_seconds)
        scenario = by_id(scenario_id)
        transformed_files = TRANSFORMS[name](dict(scenario["files"]))
        transformed = run_http(
            scenario_id,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            files=transformed_files,
        )
        rows.append(compare_transform(name, baselines[scenario_id], transformed))
    return {
        "method": "Factual fields from the stored report. Wording is not compared.",
        "baselines": {key: value.get("factual") for key, value in baselines.items()},
        "transforms": rows,
        "passed": sum(1 for row in rows if row["outcome"] == "pass"),
        "failed": sum(1 for row in rows if row["outcome"] != "pass"),
    }


def offline_report(scenario_id: str) -> dict[str, Any]:
    from scenarios.catalog import by_id as load

    scenario = load(scenario_id)
    evidence = evidence_for(scenario)
    from app.evidence.engine import analyze_evidence

    analysis = analyze_evidence(evidence, title=scenario["title"], description=scenario["description"])
    return evaluate_investigation(scenario, analysis, evidence)
