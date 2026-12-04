# HTTP API

Base path: `/api/v1`. The browser calls Next.js at the same path. Next.js forwards the cookie and `X-CSRF-Token` to FastAPI.

Errors use `{ "error": { "code", "message", "request_id" } }`.

Mutating routes require the session cookie and a matching `X-CSRF-Token` (double submit, cookie `so_csrf`).

## Auth

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/register` | Creates an org and an owner. Sets cookies |
| POST | `/auth/login` | Rate limited. Sets `so_session` (HttpOnly) and `so_csrf` |
| POST | `/auth/logout` | CSRF. Deletes the session |
| GET | `/auth/me` | Current user |
| PATCH | `/auth/me` | CSRF. Updates the display name |
| POST | `/auth/password` | CSRF. Verifies the current password |

## Product

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health`, `/ready` | Liveness, and database plus Redis |
| GET | `/scenarios` | Symptom catalog only. No expected root cause |
| GET | `/dashboard` | Counts and recent incidents |
| GET | `/incidents` | Filters: `severity`, `status`, `service`, `q` |
| POST | `/incidents` | CSRF. Opens a simulated incident from a scenario key |
| GET | `/incidents/{id}` | Read-only. Includes `needs_continuation`. Does not claim or execute |
| POST | `/incidents/{id}/investigations` | CSRF. Queues one run. Local Compose also enqueues ARQ |
| POST | `/incidents/{id}/follow-ups` | CSRF. Stores the answer. Does not mark the run running |
| POST | `/incidents/{id}/approvals/{approval_id}` | CSRF. Stores the decision. Does not mark the run running |
| POST | `/incidents/{id}/continuation` | CSRF. Claims and runs at most one unit. 409 when the lock is busy |
| POST | `/incidents/{id}/uploads/prepare` | CSRF. Presign for R2, or `mode: proxy` for local disk |
| POST | `/incidents/{id}/uploads/complete` | CSRF. Checks object size, type, and checksum when the store returns one |
| GET | `/incidents/{id}/events` | `text/event-stream`. Replays after `Last-Event-ID` |
| GET | `/services` | Service map |
| GET | `/services/health` | Simulated health and blast radius |
| GET | `/activity` | Recent events |
| GET | `/memory` | Filters and hybrid `q` |
| DELETE | `/memory/{id}` | CSRF. Soft delete |
| POST | `/documents` | CSRF. Chunk and embed |
| GET | `/evaluations/scenarios` | Ground truth. Not given to the investigator |
| POST | `/evaluations/runs` | CSRF. Runs the deterministic suite in the API process |
| GET | `/evaluations/runs` | Past scores |
| GET | `/settings` | Active provider. Never returns the API key |

## Tools

The graph and the MCP server share one registry.

Read: `search_application_logs`, `get_service_metrics`, `get_distributed_traces`, `get_recent_deployments`, `get_service_health`, `get_service_dependencies`, `search_incident_history`, `search_runbooks`.

Remediation: `restart_demo_service`, `rollback_demo_deployment`, `clear_demo_cache`, `update_demo_configuration`.

Investigators cannot call remediation tools. The planner may dry-run. The executor needs `remediation_authorized`. MCP writes require `dry_run` or an approval id whose status is `approve`.
