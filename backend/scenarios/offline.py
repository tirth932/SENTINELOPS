"""Fast evidence check used by unit tests. The HTTP runner is scenarios.runner."""

from __future__ import annotations

from app.evidence.engine import analyze_evidence
from app.files.extract import extract


def evidence_for(scenario: dict) -> list[dict]:
    rows: list[dict] = []
    index = 1
    for filename, body in scenario["files"].items():
        fragments, _injection = extract(filename, body.encode())
        for fragment in fragments:
            rows.append(
                {
                    "id": f"ev-{scenario['seed']}-{index}",
                    "source_type": fragment["source_type"],
                    "source_ref": fragment["source_ref"],
                    "content": fragment["content"],
                    "timestamp": fragment.get("observed_at") or "",
                    "attributes": fragment.get("attributes") or {},
                    "service": fragment.get("service") or "",
                    "simulated": False,
                }
            )
            index += 1
    return rows


def analyze_scenario(scenario: dict) -> tuple[dict | None, list[dict]]:
    evidence = evidence_for(scenario)
    analysis = analyze_evidence(evidence, title=scenario["title"], description=scenario["description"])
    return analysis, evidence
