"""Tool implementations. Logs and documents returned here are untrusted data."""

from __future__ import annotations

import asyncio
from typing import Any

from app.simulator.store import TelemetryStore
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


class ToolFailure(Exception):
    def __init__(self, tool: str, message: str) -> None:
        super().__init__(message)
        self.tool = tool
        self.message = message


def _guard(store: TelemetryStore, incident_id: str, tool: str) -> None:
    if tool in store.faults(incident_id):
        raise ToolFailure(tool, f"{tool} timed out in the simulated environment")


async def search_application_logs(store: TelemetryStore, args: SearchLogsInput) -> dict[str, Any]:
    _guard(store, args.incident_id, "search_application_logs")
    await asyncio.sleep(0)
    records = store.search_logs(args.incident_id, args.service, args.query, args.limit)
    return {"simulated": True, "untrusted": True, "records": records}


async def get_service_metrics(store: TelemetryStore, args: MetricsInput) -> dict[str, Any]:
    _guard(store, args.incident_id, "get_service_metrics")
    return {"simulated": True, "records": store.get_metrics(args.incident_id, args.service)}


async def get_distributed_traces(store: TelemetryStore, args: TracesInput) -> dict[str, Any]:
    _guard(store, args.incident_id, "get_distributed_traces")
    return {
        "simulated": True,
        "untrusted": True,
        "records": store.get_traces(args.incident_id, args.service),
    }


async def get_recent_deployments(store: TelemetryStore, args: DeploymentsInput) -> dict[str, Any]:
    _guard(store, args.incident_id, "get_recent_deployments")
    return {"simulated": True, "records": store.get_deployments(args.incident_id, args.service)}


async def get_service_health(store: TelemetryStore, args: HealthInput) -> dict[str, Any]:
    _guard(store, args.incident_id, "get_service_health")
    return {"simulated": True, "records": store.get_health(args.incident_id, args.service)}


async def get_service_dependencies(store: TelemetryStore, args: DependenciesInput) -> dict[str, Any]:
    return {"simulated": True, "records": store.get_dependencies(args.service)}


async def search_incident_history(store: TelemetryStore, args: SearchInput) -> dict[str, Any]:
    return {
        "simulated": True,
        "untrusted": True,
        "records": store.search_history(args.query),
        "note": "Historical incidents are context. They are not proof of the current cause.",
    }


async def search_runbooks(store: TelemetryStore, args: SearchInput) -> dict[str, Any]:
    return {"records": store.search_runbooks(args.query)}


async def restart_demo_service(store: TelemetryStore, args: RestartInput) -> dict[str, Any]:
    return store.mutate(
        args.incident_id,
        "restart_demo_service",
        {"service": args.service},
        dry_run=args.dry_run,
        idempotency_key=args.idempotency_key,
    )


async def rollback_demo_deployment(store: TelemetryStore, args: RollbackInput) -> dict[str, Any]:
    return store.mutate(
        args.incident_id,
        "rollback_demo_deployment",
        {"service": args.service, "deployment_id": args.deployment_id},
        dry_run=args.dry_run,
        idempotency_key=args.idempotency_key,
    )


async def clear_demo_cache(store: TelemetryStore, args: ClearCacheInput) -> dict[str, Any]:
    return store.mutate(
        args.incident_id,
        "clear_demo_cache",
        {"service": args.service},
        dry_run=args.dry_run,
        idempotency_key=args.idempotency_key,
    )


async def update_demo_configuration(store: TelemetryStore, args: UpdateConfigInput) -> dict[str, Any]:
    return store.mutate(
        args.incident_id,
        "update_demo_configuration",
        {"service": args.service, "key": args.key, "value": args.value},
        dry_run=args.dry_run,
        idempotency_key=args.idempotency_key,
    )
