"""Write evidence files and a separate ground-truth file. The truth file is never uploaded."""

from __future__ import annotations

import json
from pathlib import Path

_TRUTH_KEYS = (
    "id",
    "name",
    "split",
    "difficulty",
    "seed",
    "version",
    "cause",
    "alternatives",
    "decision",
    "sufficient",
    "causes",
    "also",
    "required_phrases",
    "forbid_phrases",
    "recovery_complete",
    "missing_telemetry",
    "contradictions",
    "observations",
    "timeline",
    "recovery",
    "services",
    "infrastructure",
)


def public_text(scenario: dict) -> dict[str, str]:
    return {"title": scenario["title"], "description": scenario["description"]}


def evidence_files(scenario: dict) -> dict[str, str]:
    return dict(scenario["files"])


def ground_truth(scenario: dict) -> dict:
    return {key: scenario.get(key) for key in _TRUTH_KEYS}


def leak_markers(scenario: dict) -> list[str]:
    markers = [str(scenario["cause"])]
    markers.extend(str(item) for item in scenario.get("alternatives") or [])
    markers.extend(str(item) for item in scenario.get("causes") or [])
    markers.extend(str(item) for item in scenario.get("also") or [])
    markers.append(str(scenario["id"]))
    return [item for item in markers if item and item not in {"multiple", "insufficient"}]


def assert_isolated(scenario: dict) -> None:
    public = json.dumps(public_text(scenario)).lower()
    files = "\n".join(evidence_files(scenario).values()).lower()
    names = " ".join(evidence_files(scenario)).lower()
    for marker in leak_markers(scenario):
        token = marker.lower()
        if token in public or token in files or token in names:
            raise AssertionError(f"{scenario['id']} leaks {marker}")


def write_scenario(scenario: dict, directory: Path) -> Path:
    assert_isolated(scenario)
    root = directory / scenario["id"]
    evidence = root / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    for name, body in evidence_files(scenario).items():
        (evidence / name).write_text(body, encoding="utf-8")
    truth = root / "ground_truth.json"
    truth.write_text(json.dumps(ground_truth(scenario), indent=2, sort_keys=True), encoding="utf-8")
    return root
