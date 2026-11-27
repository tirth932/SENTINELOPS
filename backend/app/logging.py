"""Structured logs with correlation ids."""

import logging
import uuid
from contextvars import ContextVar
from typing import Any, cast

import structlog
from structlog.typing import EventDict, WrappedLogger

request_id_var: ContextVar[str] = ContextVar("request_id", default="")
incident_id_var: ContextVar[str] = ContextVar("incident_id", default="")
run_id_var: ContextVar[str] = ContextVar("run_id", default="")


def _add_correlation(_logger: WrappedLogger, _method: str, event: EventDict) -> EventDict:
    if rid := request_id_var.get():
        event["request_id"] = rid
    if iid := incident_id_var.get():
        event["incident_id"] = iid
    if run := run_id_var.get():
        event["run_id"] = run
    return event


def setup_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            cast(Any, _add_correlation),
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        cache_logger_on_first_use=True,
    )


def new_request_id() -> str:
    return uuid.uuid4().hex


log = structlog.get_logger("sentinelops")
