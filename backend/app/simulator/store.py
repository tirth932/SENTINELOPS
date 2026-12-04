"""Telemetry stores. Unit tests use memory. The API and worker use Postgres."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

from app.simulator.catalog import DEPENDENCIES, RUNBOOKS
from app.simulator.physics import action_fixes
from app.simulator.worlds import build_worlds, misleading_history


class TelemetryStore(Protocol):
    def bind(self, incident_id: str, scenario_key: str) -> None: ...

    def scenario_for(self, incident_id: str) -> str: ...

    def search_logs(self, incident_id: str, service: str | None, query: str | None, limit: int) -> list[dict]: ...

    def get_metrics(self, incident_id: str, service: str) -> list[dict]: ...

    def get_traces(self, incident_id: str, service: str | None) -> list[dict]: ...

    def get_deployments(self, incident_id: str, service: str | None) -> list[dict]: ...

    def get_health(self, incident_id: str, service: str | None) -> list[dict]: ...

    def get_dependencies(self, service: str | None) -> list[dict]: ...

    def search_history(self, query: str) -> list[dict]: ...

    def search_runbooks(self, query: str) -> list[dict]: ...

    def faults(self, incident_id: str) -> list[str]: ...

    def mutate(
        self,
        incident_id: str,
        tool: str,
        arguments: dict,
        *,
        dry_run: bool,
        idempotency_key: str,
    ) -> dict: ...


def _iso(value: datetime) -> str:
    return value.isoformat()


def _public_log(row: dict) -> dict:
    return {
        "id": row["id"],
        "service": row["service"],
        "timestamp": _iso(row["timestamp"]) if isinstance(row["timestamp"], datetime) else row["timestamp"],
        "level": row["level"],
        "message": row["message"],
        "simulated": True,
        "untrusted": True,
    }


def _public_metric(row: dict) -> dict:
    return {
        "id": row["id"],
        "service": row["service"],
        "timestamp": _iso(row["timestamp"]) if isinstance(row["timestamp"], datetime) else row["timestamp"],
        "cpu_percent": row["cpu_percent"],
        "memory_percent": row["memory_percent"],
        "latency_ms_p95": row["latency_ms_p95"],
        "error_rate": row["error_rate"],
        "db_pool_used": row.get("db_pool_used"),
        "db_pool_max": row.get("db_pool_max"),
        "simulated": True,
    }


class InMemoryTelemetryStore:
    def __init__(self) -> None:
        self.worlds = build_worlds()
        self.bindings: dict[str, str] = {}
        self.mutations: dict[str, list[dict]] = {}
        self.idempotency: dict[str, dict] = {}
        self.on_mutation: Callable[[str, dict], None] | None = None
        self.history = misleading_history()
        self.runbooks = list(RUNBOOKS)

    def bind(self, incident_id: str, scenario_key: str) -> None:
        if scenario_key not in self.worlds:
            raise KeyError(scenario_key)
        self.bindings[incident_id] = scenario_key

    def scenario_for(self, incident_id: str) -> str:
        try:
            return self.bindings[incident_id]
        except KeyError as exc:
            raise KeyError(f"incident {incident_id} is not bound to a scenario") from exc

    def _world(self, incident_id: str) -> dict:
        return self.worlds[self.scenario_for(incident_id)]

    def _recovered(self, incident_id: str) -> bool:
        return any(item["recovered"] for item in self.mutations.get(incident_id, []))

    def search_logs(self, incident_id: str, service: str | None, query: str | None, limit: int) -> list[dict]:
        rows = self._world(incident_id)["logs"]
        if service:
            rows = [row for row in rows if row["service"] == service]
        if query:
            needle = query.lower()
            rows = [row for row in rows if needle in row["message"].lower()]
        return [_public_log(row) for row in rows[:limit]]

    def get_metrics(self, incident_id: str, service: str) -> list[dict]:
        rows = [row for row in self._world(incident_id)["metrics"] if row["service"] == service]
        public = [_public_metric(row) for row in rows]
        if self._recovered(incident_id) and public:
            last = dict(public[-1])
            last["id"] = f"met-recovered-{incident_id[:8]}"
            last["error_rate"] = 0.0
            last["latency_ms_p95"] = 150
            last["cpu_percent"] = 20
            last["db_pool_used"] = 2
            last["recovered"] = True
            public.append(last)
        return public

    def get_traces(self, incident_id: str, service: str | None) -> list[dict]:
        rows = self._world(incident_id)["traces"]
        if service:
            rows = [row for row in rows if row["service"] == service or row.get("downstream") == service]
        return [
            {
                "id": row["id"],
                "trace_id": row["trace_id"],
                "service": row["service"],
                "operation": row["operation"],
                "timestamp": _iso(row["timestamp"]),
                "duration_ms": row["duration_ms"],
                "status": row["status"],
                "error": row["error"],
                "downstream": row["downstream"],
                "simulated": True,
                "untrusted": True,
            }
            for row in rows
        ]

    def get_deployments(self, incident_id: str, service: str | None) -> list[dict]:
        rows = self._world(incident_id)["deployments"]
        if service:
            rows = [row for row in rows if row["service"] == service]
        return [
            {
                "id": row["id"],
                "service": row["service"],
                "version": row["version"],
                "timestamp": _iso(row["timestamp"]),
                "summary": row["summary"],
                "author": row["author"],
                "simulated": True,
            }
            for row in rows
        ]

    def get_health(self, incident_id: str, service: str | None) -> list[dict]:
        rows = self._world(incident_id)["health"]
        if self._recovered(incident_id):
            rows = [
                {
                    **row,
                    "status": "healthy",
                    "error_rate": 0.0,
                    "latency_ms_p95": 150,
                    "message": "Recovered in the simulated environment after the approved action.",
                }
                for row in rows
            ]
        if service:
            rows = [row for row in rows if row["service"] == service]
        return [{**row, "simulated": True} for row in rows]

    def get_dependencies(self, service: str | None) -> list[dict]:
        edges = [{"upstream": up, "downstream": down, "simulated": True} for up, down in DEPENDENCIES]
        if service:
            edges = [edge for edge in edges if edge["upstream"] == service or edge["downstream"] == service]
        return edges

    def search_history(self, query: str) -> list[dict]:
        needle = query.lower()
        return [
            item
            for item in self.history
            if needle in item["title"].lower() or needle in item["service"].lower() or not needle
        ]

    def search_runbooks(self, query: str) -> list[dict]:
        needle = query.lower()
        return [
            item
            for item in self.runbooks
            if not needle or needle in item["title"].lower() or needle in item["content"].lower()
        ]

    def faults(self, incident_id: str) -> list[str]:
        return list(self._world(incident_id)["faults"])

    def mutate(
        self,
        incident_id: str,
        tool: str,
        arguments: dict,
        *,
        dry_run: bool,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if idempotency_key and idempotency_key in self.idempotency:
            prior = dict(self.idempotency[idempotency_key])
            prior["idempotent_replay"] = True
            return prior
        scenario = self.scenario_for(incident_id)
        fixes = action_fixes(scenario, tool, arguments)
        result = {
            "tool": tool,
            "arguments": arguments,
            "dry_run": dry_run,
            "simulated": True,
            "would_recover": fixes,
            "recovered": False,
            "message": (
                "Dry run only. No simulated state was changed."
                if dry_run
                else (
                    "Simulated environment updated. Service health should recover."
                    if fixes
                    else "Action ran in the simulated environment but did not clear the fault."
                )
            ),
        }
        if not dry_run:
            result["recovered"] = fixes
            recorded = {
                "tool": tool,
                "arguments": arguments,
                "recovered": fixes,
                "result": result,
                "idempotency_key": idempotency_key,
            }
            self.mutations.setdefault(incident_id, []).append(recorded)
            if idempotency_key:
                self.idempotency[idempotency_key] = dict(result)
            if self.on_mutation is not None:
                self.on_mutation(incident_id, recorded)
        return result
