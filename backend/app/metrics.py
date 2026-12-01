"""Low-cardinality counters. Labels are a fixed set of statuses, never ids."""

from __future__ import annotations

import threading
import time
from pathlib import Path

_HTTP_CLASSES = ("2xx", "3xx", "4xx", "5xx")
_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)
_JOBS = ("completed", "failed", "cancelled", "interrupted", "recovered")
_INVESTIGATIONS = {
    "root_cause_identified",
    "needs_evidence",
    "awaiting_configuration",
    "failed",
    "partially_completed",
    "completed",
    "cancelled",
    "escalated",
    "resolved",
    "awaiting_approval",
    "awaiting_input",
}

_lock = threading.Lock()
_http_count: dict[str, int] = {item: 0 for item in _HTTP_CLASSES}
_http_buckets: dict[str, dict[float, int]] = {item: {bound: 0 for bound in _BUCKETS} for item in _HTTP_CLASSES}
_http_sum: dict[str, float] = {item: 0.0 for item in _HTTP_CLASSES}
_http_obs: dict[str, int] = {item: 0 for item in _HTTP_CLASSES}
_active = 0
_rate_limited = 0
_jobs: dict[str, int] = {item: 0 for item in _JOBS}
_job_buckets: dict[float, int] = {bound: 0 for bound in _BUCKETS}
_job_sum = 0.0
_job_obs = 0
_investigations: dict[str, int] = {item: 0 for item in sorted(_INVESTIGATIONS | {"other"})}
_extraction_failures = 0
_redis_client = None
_redis_failed_at = 0.0
_sample: dict[str, tuple[float, float]] = {}


def status_class(code: int) -> str:
    if code >= 500:
        return "5xx"
    if code >= 400:
        return "4xx"
    if code >= 300:
        return "3xx"
    return "2xx"


def investigation_label(status: str) -> str:
    return status if status in _INVESTIGATIONS else "other"


def _observe(buckets: dict[float, int], value: float) -> None:
    for bound in _BUCKETS:
        if value <= bound:
            buckets[bound] += 1


def inc_active() -> None:
    global _active
    with _lock:
        _active += 1


def dec_active() -> None:
    global _active
    with _lock:
        _active = max(0, _active - 1)


def observe_http(code: int, seconds: float) -> None:
    label = status_class(code)
    with _lock:
        _http_count[label] += 1
        _observe(_http_buckets[label], seconds)
        _http_sum[label] += seconds
        _http_obs[label] += 1


def record_rate_limit() -> None:
    global _rate_limited
    with _lock:
        _rate_limited += 1


def _redis():
    global _redis_client, _redis_failed_at
    if _redis_client is not None:
        return _redis_client
    if time.monotonic() - _redis_failed_at < 5:
        return None
    try:
        import redis

        from app.config import get_settings

        client = redis.Redis.from_url(
            get_settings().redis_url,
            socket_connect_timeout=0.2,
            socket_timeout=0.2,
            decode_responses=True,
        )
        client.ping()
        _redis_client = client
        return client
    except Exception:
        _redis_failed_at = time.monotonic()
        return None


def _redis_failed() -> None:
    global _redis_client, _redis_failed_at
    _redis_client = None
    _redis_failed_at = time.monotonic()


def record_job(outcome: str, seconds: float) -> None:
    global _job_sum, _job_obs
    label = outcome if outcome in _JOBS else "failed"
    client = _redis()
    if client is not None:
        try:
            client.incr(f"so:m:jobs_total:{label}")
            if seconds > 0:
                for bound in _BUCKETS:
                    if seconds <= bound:
                        client.incr(f"so:m:job_duration_bucket:{bound}")
                client.incrbyfloat("so:m:job_duration_sum", seconds)
                client.incr("so:m:job_duration_count")
            return
        except Exception:
            _redis_failed()
    with _lock:
        _jobs[label] += 1
        if seconds > 0:
            _observe(_job_buckets, seconds)
            _job_sum += seconds
            _job_obs += 1


def record_investigation(status: str) -> None:
    label = investigation_label(status)
    client = _redis()
    if client is not None:
        try:
            client.incr(f"so:m:investigations_total:{label}")
            return
        except Exception:
            _redis_failed()
    with _lock:
        _investigations[label] += 1


def record_extraction_failure() -> None:
    global _extraction_failures
    client = _redis()
    if client is not None:
        try:
            client.incr("so:m:extraction_failures_total")
            return
        except Exception:
            _redis_failed()
    with _lock:
        _extraction_failures += 1


def touch_worker() -> None:
    client = _redis()
    if client is None:
        return
    try:
        client.set("so:m:worker_heartbeat", "1", ex=30)
    except Exception:
        return


def _cached(name: str, producer) -> float:
    now = time.monotonic()
    cached = _sample.get(name)
    if cached is not None and now - cached[0] < 5:
        return cached[1]
    try:
        value = float(producer())
    except Exception:
        value = 0.0
    _sample[name] = (now, value)
    return value


def _redis_up() -> float:
    client = _redis()
    if client is None:
        return 0.0
    try:
        return 1.0 if client.ping() else 0.0
    except Exception:
        return 0.0


def _queue_depth() -> float:
    client = _redis()
    if client is None:
        return 0.0
    try:
        return float(client.zcard("arq:queue"))
    except Exception:
        return 0.0


def _worker_up() -> float:
    client = _redis()
    if client is None:
        return 0.0
    try:
        return 1.0 if client.exists("so:m:worker_heartbeat") else 0.0
    except Exception:
        return 0.0


def _storage_up() -> float:
    from app.storage import storage_available

    return 1.0 if storage_available() else 0.0


def _pool() -> tuple[float, float]:
    from app.db import engine

    pool = engine.pool
    return float(pool.checkedout()), float(pool.size())


def _rss_bytes() -> float:
    path = Path("/proc/self/status")
    if not path.is_file():
        return 0.0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("VmRSS:"):
            return float(line.split()[1]) * 1024
    return 0.0


def _cpu_seconds() -> float:
    path = Path("/proc/self/stat")
    if not path.is_file():
        return 0.0
    fields = path.read_text(encoding="utf-8").split()
    # utime and stime are clock ticks at fields 14 and 15.
    ticks = float(fields[13]) + float(fields[14])
    return ticks / 100.0


def _remote_int(key: str) -> int:
    client = _redis()
    if client is None:
        return 0
    try:
        raw = client.get(key)
        return int(float(raw)) if raw else 0
    except Exception:
        return 0


def render() -> str:
    """Prometheus text. Series names stay finite."""

    lines: list[str] = []

    def gauge(name: str, value: float, help_text: str) -> None:
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")
        lines.append(f"{name} {value}")

    def counter(name: str, value: float, help_text: str, labels: str = "") -> None:
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} counter")
        suffix = "{" + labels + "}" if labels else ""
        lines.append(f"{name}{suffix} {value}")

    with _lock:
        http_count = dict(_http_count)
        http_buckets = {key: dict(value) for key, value in _http_buckets.items()}
        http_sum = dict(_http_sum)
        http_obs = dict(_http_obs)
        active = _active
        limited = _rate_limited
        jobs = dict(_jobs)
        job_buckets = dict(_job_buckets)
        job_sum = _job_sum
        job_obs = _job_obs
        investigations = dict(_investigations)
        extraction_failures = _extraction_failures

    lines.append("# HELP sentinelops_http_requests_total HTTP responses by status class")
    lines.append("# TYPE sentinelops_http_requests_total counter")
    for label in _HTTP_CLASSES:
        lines.append(f'sentinelops_http_requests_total{{status_class="{label}"}} {http_count[label]}')
    lines.append("# HELP sentinelops_http_request_duration_seconds Request latency")
    lines.append("# TYPE sentinelops_http_request_duration_seconds histogram")
    for label in _HTTP_CLASSES:
        for bound in _BUCKETS:
            lines.append(
                "sentinelops_http_request_duration_seconds_bucket"
                f'{{status_class="{label}",le="{bound}"}} {http_buckets[label][bound]}'
            )
        lines.append(
            "sentinelops_http_request_duration_seconds_bucket"
            f'{{status_class="{label}",le="+Inf"}} {http_obs[label]}'
        )
        lines.append(
            f'sentinelops_http_request_duration_seconds_sum{{status_class="{label}"}} {http_sum[label]}'
        )
        lines.append(
            f'sentinelops_http_request_duration_seconds_count{{status_class="{label}"}} {http_obs[label]}'
        )
    gauge("sentinelops_http_active_requests", active, "In-flight HTTP requests in this process")
    counter("sentinelops_rate_limit_rejections_total", limited, "Rate-limit rejections in this process")

    lines.append("# HELP sentinelops_jobs_total Worker job outcomes")
    lines.append("# TYPE sentinelops_jobs_total counter")
    for label in _JOBS:
        total = jobs[label] + _remote_int(f"so:m:jobs_total:{label}")
        lines.append(f'sentinelops_jobs_total{{outcome="{label}"}} {total}')
    lines.append("# HELP sentinelops_job_duration_seconds Job processing time")
    lines.append("# TYPE sentinelops_job_duration_seconds histogram")
    remote_count = _remote_int("so:m:job_duration_count")
    for bound in _BUCKETS:
        remote_bucket = _remote_int(f"so:m:job_duration_bucket:{bound}")
        lines.append(
            f'sentinelops_job_duration_seconds_bucket{{le="{bound}"}} {job_buckets[bound] + remote_bucket}'
        )
    lines.append(f'sentinelops_job_duration_seconds_bucket{{le="+Inf"}} {job_obs + remote_count}')
    remote_sum = 0.0
    client = _redis()
    if client is not None:
        try:
            raw_sum = client.get("so:m:job_duration_sum")
            remote_sum = float(raw_sum) if raw_sum else 0.0
        except Exception:
            remote_sum = 0.0
    lines.append(f"sentinelops_job_duration_seconds_sum {job_sum + remote_sum}")
    lines.append(f"sentinelops_job_duration_seconds_count {job_obs + remote_count}")

    lines.append("# HELP sentinelops_investigations_total Investigation outcomes")
    lines.append("# TYPE sentinelops_investigations_total counter")
    for label in sorted(investigations):
        total = investigations[label] + _remote_int(f"so:m:investigations_total:{label}")
        lines.append(f'sentinelops_investigations_total{{outcome="{label}"}} {total}')
    extraction = extraction_failures + _remote_int("so:m:extraction_failures_total")
    counter("sentinelops_extraction_failures_total", extraction, "Evidence extraction failures")
    gauge("sentinelops_queue_depth", _cached("queue", _queue_depth), "ARQ queue depth")
    gauge("sentinelops_worker_up", _cached("worker", _worker_up), "Worker heartbeat present")
    gauge("sentinelops_redis_up", _cached("redis", _redis_up), "Redis ping succeeded")
    gauge("sentinelops_storage_up", _cached("storage", _storage_up), "Upload storage answered")
    checked, size = _pool()
    gauge("sentinelops_db_pool_checked_out", checked, "SQLAlchemy connections checked out")
    gauge("sentinelops_db_pool_size", size, "SQLAlchemy pool size")
    gauge("sentinelops_process_rss_bytes", _rss_bytes(), "Process resident memory when /proc is available")
    gauge("sentinelops_process_cpu_seconds", _cpu_seconds(), "Process CPU time when /proc is available")
    gauge("sentinelops_process_up", 1, "Metrics endpoint process is running")
    lines.append("")
    return "\n".join(lines)
