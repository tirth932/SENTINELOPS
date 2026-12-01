"""Structured logs with correlation ids. Secret values are redacted."""

import logging
import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar
from functools import wraps
from typing import Any, cast

import structlog
from structlog.typing import EventDict, WrappedLogger

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")
incident_id_var: ContextVar[str] = ContextVar("incident_id", default="")
run_id_var: ContextVar[str] = ContextVar("run_id", default="")
org_id_var: ContextVar[str] = ContextVar("org_id", default="")
service_var: ContextVar[str] = ContextVar("service", default="sentinelops-api")

_SENSITIVE_PARTS = {"password", "secret", "token", "authorization", "cookie"}
_COUNT_SUFFIXES = ("_count", "_budget", "_tokens")


def _sensitive_key(key: str) -> bool:
    lowered = key.lower().replace("-", "_")
    if lowered.endswith(_COUNT_SUFFIXES):
        return False
    if lowered in {"database_url", "api_key", "apikey", "secret_key", "access_token", "refresh_token"}:
        return True
    if "api_key" in lowered or "database_url" in lowered or lowered.endswith("_secret"):
        return True
    parts = set(lowered.split("_"))
    return bool(parts & _SENSITIVE_PARTS)


def _redact(_logger: WrappedLogger, _method: str, event: EventDict) -> EventDict:
    for key in list(event):
        if key != "event" and _sensitive_key(str(key)):
            event[key] = "[redacted]"
    return event


def _add_correlation(_logger: WrappedLogger, _method: str, event: EventDict) -> EventDict:
    if rid := request_id_var.get():
        event["request_id"] = rid
    if correlation := correlation_id_var.get():
        event["correlation_id"] = correlation
    if iid := incident_id_var.get():
        event["incident_id"] = iid
    if run := run_id_var.get():
        event["run_id"] = run
    if org := org_id_var.get():
        event["org_id"] = org
    event["service"] = service_var.get() or "sentinelops-api"
    event.setdefault("error_category", "none")
    return event


def _add_environment(_logger: WrappedLogger, _method: str, event: EventDict) -> EventDict:
    from app.config import get_settings

    event["environment"] = get_settings().app_env
    event["version"] = get_settings().app_version
    event["git_sha"] = get_settings().git_sha or "unknown"
    return event


def setup_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            cast(Any, _add_correlation),
            cast(Any, _add_environment),
            cast(Any, _redact),
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def new_request_id() -> str:
    return uuid.uuid4().hex


def stage(name: str) -> Callable:
    """Log the wall time of one investigation stage. The label is a fixed name."""

    def wrap(fn):
        @wraps(fn)
        async def inner(*args, **kwargs):
            started = time.perf_counter()
            outcome = "ok"
            try:
                return await fn(*args, **kwargs)
            except Exception:
                outcome = "error"
                raise
            finally:
                log.info(
                    "stage",
                    stage=name,
                    duration_ms=round((time.perf_counter() - started) * 1000, 3),
                    outcome=outcome,
                )

        return inner

    return wrap


log = structlog.get_logger("sentinelops")
