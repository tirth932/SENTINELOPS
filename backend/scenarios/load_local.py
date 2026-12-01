"""Fixed local load sample. These numbers are this machine, not a cloud capacity test.

Concurrency is 8. The sample window is 10 seconds. Each worker alternates
GET /api/v1/health and GET /api/v1/ready.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path


def _one(url: str) -> tuple[float, int]:
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            response.read()
            return time.perf_counter() - started, response.status
    except urllib.error.HTTPError as exc:
        return time.perf_counter() - started, exc.code


def run(base: str, concurrency: int, seconds: float) -> dict:
    deadline = time.perf_counter() + seconds
    samples: list[tuple[float, int]] = []
    errors = 0

    def worker() -> None:
        nonlocal errors
        flip = False
        while time.perf_counter() < deadline:
            path = "/api/v1/ready" if flip else "/api/v1/health"
            flip = not flip
            try:
                duration, status = _one(base.rstrip("/") + path)
            except Exception:
                errors += 1
                continue
            samples.append((duration, status))
            if status >= 500:
                errors += 1

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        for future in futures:
            future.result()
    elapsed = time.perf_counter() - started
    durations = sorted(item[0] for item in samples)
    def percentile(rank: float) -> float | None:
        if not durations:
            return None
        index = min(len(durations) - 1, max(0, int(round(rank * (len(durations) - 1)))))
        return round(durations[index] * 1000, 3)

    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": "local",
        "cloud_performance": False,
        "base_url": base,
        "concurrency": concurrency,
        "requested_seconds": seconds,
        "elapsed_seconds": round(elapsed, 3),
        "requests": len(samples),
        "errors": errors,
        "throughput_rps": round(len(samples) / elapsed, 3) if elapsed else 0,
        "latency_ms": {
            "p50": percentile(0.50),
            "p95": percentile(0.95),
            "p99": percentile(0.99) if len(durations) >= 100 else None,
        },
        "status_counts": {
            str(code): sum(1 for _duration, status in samples if status == code)
            for code in sorted({status for _duration, status in samples})
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Local health and readiness load sample.")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    try:
        urllib.request.urlopen(args.base.rstrip("/") + "/api/v1/health", timeout=3).read()
    except Exception as exc:
        payload = {
            "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "executed": False,
            "blocker": "environmental",
            "reason": f"API did not answer before the sample: {exc.__class__.__name__}",
            "concurrency": args.concurrency,
            "requested_seconds": args.seconds,
            "cloud_performance": False,
        }
    else:
        payload = run(args.base, args.concurrency, args.seconds)
        payload["executed"] = True
    text = json.dumps(payload, indent=2)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if payload.get("executed", True) else 0


if __name__ == "__main__":
    raise SystemExit(main())
