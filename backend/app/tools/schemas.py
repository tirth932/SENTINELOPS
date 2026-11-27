"""Strict tool inputs. Unknown fields are rejected."""

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchLogsInput(_Strict):
    incident_id: str
    service: str | None = None
    query: str | None = None
    limit: int = Field(default=50, ge=1, le=200)


class MetricsInput(_Strict):
    incident_id: str
    service: str


class TracesInput(_Strict):
    incident_id: str
    service: str | None = None


class DeploymentsInput(_Strict):
    incident_id: str
    service: str | None = None


class HealthInput(_Strict):
    incident_id: str
    service: str | None = None


class DependenciesInput(_Strict):
    service: str | None = None


class SearchInput(_Strict):
    query: str = ""


class RestartInput(_Strict):
    incident_id: str
    service: str
    dry_run: bool = False
    idempotency_key: str = ""


class RollbackInput(_Strict):
    incident_id: str
    service: str
    deployment_id: str | None = None
    dry_run: bool = False
    idempotency_key: str = ""


class ClearCacheInput(_Strict):
    incident_id: str
    service: str
    dry_run: bool = False
    idempotency_key: str = ""


class UpdateConfigInput(_Strict):
    incident_id: str
    service: str
    key: str
    value: str
    dry_run: bool = False
    idempotency_key: str = ""
