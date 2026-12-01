"""Scenario lab CLI. Example: python -m scenarios --offline redis-outage"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from scenarios.catalog import all_scenarios
from scenarios.evaluate import citation_validation_report
from scenarios.runner import offline_report, run_http, run_transforms


def _write(directory: Path, name: str, payload: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a SentinelOps scenario.")
    parser.add_argument("scenario_id", nargs="?", default="")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--offline", action="store_true", help="Score the deterministic engine. This does not upload.")
    parser.add_argument("--api", default="", help="Base URL of a running API, for the real upload path.")
    parser.add_argument("--split", default="", choices=["", "development", "heldout"])
    parser.add_argument("--timeout", type=float, default=180, help="Seconds for attachment processing and, separately, the investigation.")
    parser.add_argument("--out", default="", help="Directory for scenario_results.json and transform_results.json.")
    parser.add_argument("--transforms", action="store_true", help="Upload all 15 transforms after the scenario run.")
    args = parser.parse_args()
    if args.list:
        for item in all_scenarios():
            if args.split and item["split"] != args.split:
                continue
            print(f"{item['id']} {item['split']} {item['difficulty']}")
        return
    ids = [args.scenario_id] if args.scenario_id else [
        item["id"] for item in all_scenarios() if not args.split or item["split"] == args.split
    ]
    if not ids and not args.transforms:
        raise SystemExit("scenario id required")
    out = Path(args.out) if args.out else None
    if out is not None and not args.offline:
        _write(out, "citation_validation.json", citation_validation_report())
    reports = []
    for scenario_id in ids:
        if args.api:
            reports.append(run_http(scenario_id, base_url=args.api, timeout_seconds=args.timeout))
        else:
            reports.append(offline_report(scenario_id))
    if out is not None and args.api:
        passed = sum(1 for item in reports if item.get("overall") == "pass")
        _write(
            out,
            "scenario_results.json",
            {
                "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "api": args.api,
                "timeout_seconds": args.timeout,
                "passed": passed,
                "failed": len(reports) - passed,
                "scenarios": reports,
            },
        )
    transform_report = None
    if args.transforms:
        if not args.api:
            raise SystemExit("--transforms requires --api")
        transform_report = run_transforms(args.api, timeout_seconds=args.timeout)
        if out is not None:
            _write(out, "transform_results.json", transform_report)
    printable = reports if len(reports) != 1 else reports[0]
    print(json.dumps(printable if not transform_report else {"scenarios": printable, "transforms": transform_report}, indent=2))
    failed = any(item.get("overall") != "pass" for item in reports)
    if transform_report and transform_report["failed"]:
        failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
