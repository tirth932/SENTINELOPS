# Database schema

Postgres 16 with the `vector` extension. Primary keys are UUIDs. Tenant-owned tables carry `org_id`. JSONB is limited to tool arguments, tool results, event payloads, reports, and similar flexible documents. `audit_logs` and `incident_events` are append-only in application code (events are inserted, not updated).

Alembic revision `0001` enables `vector` and creates the tables from the SQLAlchemy metadata.

## Identity

- `organizations`
- `users` — email unique, Argon2 `password_hash`
- `memberships` — user, org, role
- `sessions` — SHA-256 token hash, CSRF token, expiry, user agent, IP

## Operations

- `services`, `service_dependencies`
- `incidents` — `public_id`, severity, status, `scenario_key`, `data_origin`
- `incident_events` — unique `(incident_id, seq)`
- `agent_runs` — status, `thread_id`, provider, model, usage, report
- `agent_tasks`, `agent_tool_calls`
- `evidence_records`, `root_cause_hypotheses`
- `remediation_plans`, `remediation_actions`
- `approval_requests`, `approval_events`

## Memory and documents

- `memory_items` — type, status, content hash, provenance, embedding, soft delete
- `memory_relationships`
- `runbooks`
- `documents`, `document_chunks`

## Evaluation and audit

- `evaluation_datasets`, `evaluation_scenarios`, `evaluation_runs`, `evaluation_results`
- `audit_logs`

## Simulator

These tables exist so a later persistence pass can move telemetry out of process memory. The running demo reads worlds from `app/simulator/worlds.py` and records applied actions in `sim_mutations`.

- `sim_logs`, `sim_metrics`, `sim_traces`, `sim_deployments`, `sim_health`, `sim_mutations`

LangGraph checkpoint tables are created by `AsyncPostgresSaver.setup()`, not by this revision.

Local Compose credentials (`sentinel` / `sentinel`) are for development only.
