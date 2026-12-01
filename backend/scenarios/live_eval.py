"""Live provider evaluation. Ordinary tests do not call this module.

The deterministic evidence engine stays authoritative. This command records a
separate Groq run only when LLM_PROVIDER=groq and GROQ_API_KEY are set.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from scenarios.catalog import all_scenarios
from scenarios.runner import run_http


def report(api: str, timeout: float) -> dict:
    provider = os.environ.get("LLM_PROVIDER", "deterministic")
    key = os.environ.get("GROQ_API_KEY", "").strip()
    model = os.environ.get("GROQ_MODEL", "")
    base = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": provider,
        "model": model,
        "executed": False,
        "scenario_count": len(all_scenarios()),
        "ground_truth_in_prompt": False,
        "deterministic_engine_replaced": False,
        "claim_support_method": "token overlap, verbatim span, recomputed number, or causal-edge membership",
    }
    if provider != "groq" or not key:
        base["blocker"] = "credential"
        base["reason"] = "LLM_PROVIDER is not groq, or GROQ_API_KEY is empty. No live request was sent."
        return base
    scenarios = []
    for item in all_scenarios():
        scenarios.append(run_http(item["id"], base_url=api, timeout_seconds=timeout))
    passed = sum(1 for item in scenarios if item.get("overall") == "pass")
    base.update(
        {
            "executed": True,
            "api": api,
            "passed": passed,
            "failed": len(scenarios) - passed,
            "scenarios": scenarios,
        }
    )
    return base


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the 23 scenarios against a live provider.")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    payload = report(args.api, args.timeout)
    text = json.dumps(payload, indent=2)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
    if payload.get("executed") and payload.get("failed"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
