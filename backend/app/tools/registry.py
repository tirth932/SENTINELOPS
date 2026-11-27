"""Authorization, validation, timeouts, retries, and audit for every tool call."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app.simulator.store import TelemetryStore
from app.tools import handlers
from app.tools.handlers import ToolFailure
from app.tools.schemas import (
    ClearCacheInput,
    DependenciesInput,
    DeploymentsInput,
    HealthInput,
    MetricsInput,
    RestartInput,
    RollbackInput,
    SearchInput,
    SearchLogsInput,
    TracesInput,
    UpdateConfigInput,
)

READ_TOOLS = {
    "search_application_logs",
    "get_service_metrics",
    "get_distributed_traces",
    "get_recent_deployments",
    "get_service_health",
    "get_service_dependencies",
    "search_incident_history",
    "search_runbooks",
}
REMEDIATION_TOOLS = {
    "restart_demo_service",
    "rollback_demo_deployment",
    "clear_demo_cache",
    "update_demo_configuration",
}

_SPECS: dict[str, tuple[type[BaseModel], Any, str]] = {
    "search_application_logs": (SearchLogsInput, handlers.search_application_logs, "read"),
    "get_service_metrics": (MetricsInput, handlers.get_service_metrics, "read"),
    "get_distributed_traces": (TracesInput, handlers.get_distributed_traces, "read"),
    "get_recent_deployments": (DeploymentsInput, handlers.get_recent_deployments, "read"),
    "get_service_health": (HealthInput, handlers.get_service_health, "read"),
    "get_service_dependencies": (DependenciesInput, handlers.get_service_dependencies, "read"),
    "search_incident_history": (SearchInput, handlers.search_incident_history, "read"),
    "search_runbooks": (SearchInput, handlers.search_runbooks, "read"),
    "restart_demo_service": (RestartInput, handlers.restart_demo_service, "remediate"),
    "rollback_demo_deployment": (RollbackInput, handlers.rollback_demo_deployment, "remediate"),
    "clear_demo_cache": (ClearCacheInput, handlers.clear_demo_cache, "remediate"),
    "update_demo_configuration": (UpdateConfigInput, handlers.update_demo_configuration, "remediate"),
}


@dataclass
class ToolContext:
    incident_id: str
    run_id: str
    agent: str
    role: Literal["investigator", "planner", "executor"]
    remediation_authorized: bool = False


@dataclass
class ToolRegistry:
    store: TelemetryStore
    timeout_seconds: float = 10
    retries: int = 1
    budget: int = 8
    calls: list[dict[str, Any]] = field(default_factory=list)
    _counts: dict[str, int] = field(default_factory=dict)

    async def call(self, name: str, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        if name not in _SPECS:
            return self._finish(name, arguments, "error", {}, f"unknown tool {name}", False, 0)
        model, fn, kind = _SPECS[name]
        if self._counts.get(ctx.agent, 0) >= self.budget:
            return self._finish(name, arguments, "error", {}, "tool budget exceeded", False, 0)
        try:
            parsed = model.model_validate(arguments)
        except ValidationError as exc:
            return self._finish(name, arguments, "error", {}, exc.errors()[0]["msg"], False, 0)
        dry_run = bool(getattr(parsed, "dry_run", False))
        if kind == "remediate":
            if ctx.role == "investigator":
                return self._finish(name, arguments, "denied", {}, "investigators cannot call remediation tools", dry_run, 0)
            if not dry_run and not ctx.remediation_authorized:
                return self._finish(
                    name, arguments, "denied", {}, "remediation requires human approval", dry_run, 0
                )
        self._counts[ctx.agent] = self._counts.get(ctx.agent, 0) + 1
        started = time.perf_counter()
        attempt = 0
        while True:
            try:
                result = await asyncio.wait_for(fn(self.store, parsed), timeout=self.timeout_seconds)
                duration = int((time.perf_counter() - started) * 1000)
                return self._finish(name, parsed.model_dump(), "ok", result, "", dry_run, duration)
            except ToolFailure as exc:
                duration = int((time.perf_counter() - started) * 1000)
                return self._finish(name, parsed.model_dump(), "error", {}, exc.message, dry_run, duration)
            except TimeoutError:
                attempt += 1
                if attempt > self.retries:
                    duration = int((time.perf_counter() - started) * 1000)
                    return self._finish(name, parsed.model_dump(), "error", {}, "tool timed out", dry_run, duration)

    def _finish(
        self,
        name: str,
        arguments: dict,
        status: str,
        result: dict,
        error: str,
        dry_run: bool,
        duration_ms: int,
    ) -> dict[str, Any]:
        record = {
            "tool": name,
            "arguments": arguments,
            "status": status,
            "result": result,
            "error": error,
            "dry_run": dry_run,
            "duration_ms": duration_ms,
        }
        self.calls.append(record)
        return record
