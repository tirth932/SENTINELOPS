# Production architecture

This document describes the system that is in the repository today. It does not describe a cloud account, a registry, or an off-host backup destination. Those are not configured.

## Request path

```mermaid
flowchart LR
  browser[Browser] --> nextApp[Next.js]
  nextApp --> proxy[API proxy]
  proxy --> api[FastAPI]
  api --> pg[Postgres]
  api --> objects[Upload storage]
  api --> graph[LangGraph continuation]
  graph --> pg
```

Hosted requests stay on one Vercel project. The browser calls Next.js. Next.js calls the private FastAPI function at `BACKEND_URL` (locally, `API_INTERNAL_URL`). Continuation executes inside that function. Redis and the ARQ worker exist in Docker Compose only.

The browser talks only to Next.js. `frontend/src/app/api/v1/[...path]/route.ts` proxies ordinary `/api/v1/*` calls and aborts them after 8 seconds. Continuation and events have their own routes so they are not cut off by that timeout. The proxy forwards the cookie, the CSRF header, and the body. It refuses a target whose host is the Next.js host. The session cookie is set on the Next.js response.

Checkpoint writes go through `FencedSaver`. A stale claim cannot overwrite a newer checkpoint.

Production uses `LLM_PROVIDER=deterministic` and does not construct a Groq client. Development Compose may still select Groq.

Synchronous calls:

- Browser to Next.js.
- Next.js proxy to FastAPI.
- FastAPI to Postgres for auth, incidents, reports, and events.
- FastAPI to Redis for the rate-limit window and for enqueue.
- FastAPI to local upload storage for a write that finishes before the HTTP response.
- Worker to Postgres, upload storage, and, when configured, Groq.

Asynchronous work:

- `process_attachment` extracts an uploaded file.
- `run_investigation` runs the LangGraph workflow.
- `resume_investigation` continues a checkpoint after approval.
- Redis pub/sub is used by the local worker only. `GET /events` reads `incident_events` and closes after about 19 seconds.

Local job ids are `run:{id}` and `attachment:{id}`. Hosted execution uses continuation instead of ARQ.

## Frontend

Next.js App Router in `frontend/`. `frontend/src/proxy.ts` sends visitors without `so_session` from protected routes to `/login`. The Vercel configuration is the repository `vercel.json`. The frontend does not open Postgres.

## Backend API

FastAPI application in `backend/app/main.py`, routes in `backend/app/api/v1/routes.py`. That same `app` is the Vercel function entrypoint.

Development Compose runs Alembic on startup. Production and Vercel do not. A missing Redis connection does not stop the API. `GET /api/v1/health` answers when the process is up. `GET /api/v1/ready` requires Postgres and upload storage. In production, Redis is reported but does not fail readiness. Development still reports not ready when Redis is down.

## LangGraph workflow

Local Compose enqueues `run_investigation` on ARQ. A hosted deployment runs the same graph from `POST /continuation` inside the Python function. Nodes live in `backend/app/agents/nodes.py`.

`FencedSaver` wraps the Postgres checkpointer. A write is accepted only while the current claim token still owns the run. The saver is opened for the run and closed afterward.

Production forces deterministic mode and does not call Groq. Real-mode remediation stays `executable: false`.

## Evidence pipeline

Uploads are sniffed in `backend/app/files/validate.py` before they are stored. Accepted content is UTF-8 text, JPEG, PNG, WEBP, PDF, and DOCX. Video and executable bytes are rejected. The cap is 10 MB. The object key is `{org_id}/{incident_id}/{attachment_id}{ext}`.

Local Compose extracts text in the ARQ worker. The hosted function extracts during continuation. Either path writes `evidence_records` and sets the attachment to `ready` or `failed`. The deterministic engine in `backend/app/evidence/` builds timelines, categories, citations, and claim checks. Production does not ask Groq for a narrative.

## PostgreSQL

Postgres 16 with pgvector is the system of record: organizations, users, sessions, incidents, attachments, evidence, agent runs, reports, events, and LangGraph checkpoints. The Compose service `postgres` has no published port. Data is the `pgdata` volume.

## Redis

Redis 7 stores the ARQ queue, the rate-limit counters, and a pub/sub fanout. AOF is enabled on the `redisdata` volume. Compose requires a password. Redis is not the system of record. Queued and running investigations remain in `agent_runs`. After a Redis loss, `recover_stuck_runs` can enqueue work that Postgres still marks as unfinished. In-flight ARQ payloads and rate-limit windows are gone until that recovery runs.

## File storage

`get_storage()` returns local files under `UPLOAD_DIR`. Compose mounts the `uploads` volume at `/data/uploads`. Writes use a `.partial` file and `replace`, so a crash does not leave a partial object under the final name. Keys that are absolute, empty, or contain `..` are rejected.

## MCP

`python -m app.mcp_server` serves tools on port 8001. Compose publishes that port only on `127.0.0.1`. It is not a public API.

## Authentication and sessions

Passwords are Argon2 hashes. The session cookie `so_session` stores an opaque token. Postgres stores only its SHA-256. The cookie is HttpOnly, SameSite=Lax, and `Secure` when `COOKIE_SECURE=true`. Lifetime is `SESSION_TTL_HOURS` (default 12). Logout clears the cookies.

CSRF uses the non-HttpOnly cookie `so_csrf` and the header `x-csrf-token` on mutating requests. The proxy forwards that header and does not invent one.

Login and registration are rate limited. Production startup refuses a short or default `SECRET_KEY`, `COOKIE_SECURE=false`, `SEED_DEMO=true`, the Compose database password, and Groq with an empty key.

## Organization isolation

`get_principal` loads the user's membership and sets `org_id`. Incident, attachment, evidence, report, follow-up, and run queries include that id. A miss is a 404. Rate-limit keys include the organization id. Object keys are prefixed with the organization id. Cache keys for rate limits are not shared across organizations.

## External LLM provider

`LLM_PROVIDER=deterministic` is the default in Compose when the variable is unset in the shell. `LLM_PROVIDER=groq` with `GROQ_API_KEY` builds `GroqProvider` (`backend/app/agents/provider.py`). Timeouts use `LLM_TIMEOUT_SECONDS`. Ordinary tests do not call Groq.

## Deployment and network boundaries

| Boundary | What is exposed |
| --- | --- |
| Browser | Next.js origin only |
| Compose host | API port 8000, MCP on 127.0.0.1:8001 |
| Private Docker network | Postgres, Redis, API, worker, MCP |
| Secrets | `backend/.env`, Compose environment, and, when CI runs, GitHub Actions secrets |

Postgres and Redis have no host ports. The dev overlay `docker-compose.dev.yml` bind-mounts the backend tree and runs the API as root so edits are visible. The runtime image runs the server as uid 10001 via `backend/docker-entrypoint.sh`. The entrypoint is root only long enough to create the upload directory.

There is no Kubernetes manifest and no provisioned staging host in this repository.

## Backup and restore

`ops/backup_postgres.sh` writes a custom-format `pg_dump` and a sha256 sidecar. `ops/restore_postgres.sh` refuses to restore over `PGDATABASE` and loads `sentinelops_restore` by default. The Compose `backup` profile writes to the `pgbackups` volume on the same host. A second directory copy is still the same machine unless an operator mounts `BACKUP_COPY_DIR` somewhere else.

## Failure and recovery

- API migration failure: process exits. The previous process is unchanged if the new one never becomes healthy.
- Redis down at API boot: API serves, rate limits stay process-local, enqueue fails with an unavailable error.
- Worker SIGTERM: `note_interruption` records the run. A later start can enqueue `run:{id}:resume` when a checkpoint exists.
- Stuck `running` or `queued` rows: `recover_stuck_runs` on API and worker startup.
- Upload extract failure: attachment status `failed`. The incident row remains.
- Groq timeout or bad JSON: narrative stays empty. Deterministic findings are not replaced.

## Single points of failure

One Postgres instance, one Redis instance, one API process, and one worker in the Compose file. Upload bytes and backups live on the same host as Postgres. Losing that disk loses the primary data and the only backup copy.

## Persistent and ephemeral state

| Persistent | Ephemeral |
| --- | --- |
| Postgres rows and checkpoints | ARQ in-flight payloads |
| Upload volume | Rate-limit windows |
| `pgbackups` volume | Process memory, SSE connections |
| Redis AOF, until the volume is deleted | Dev overlay container filesystem outside the mounts |

## Secrets and ownership

`SECRET_KEY`, `DATABASE_URL`, `DATABASE_URL_POOLED`, `REDIS_URL`, `GROQ_API_KEY`, and Langfuse keys come from the environment. They are not in the frontend bundle. Structured logs redact fields whose names contain a password, token, secret, API key, or database URL. `DATABASE_URL` is the direct host used for advisory locks, migrations, and the LangGraph checkpointer. `DATABASE_URL_POOLED`, when set, is only the SQLAlchemy session pool. Each organization owns its rows and its upload prefix. The operator owns the host volumes.

## Bottlenecks

Investigations are capped by `max_jobs` (4) and `RUN_TIMEOUT_SECONDS` (180). Evidence extraction locks the incident row. The evidence engine is in-process and CPU-bound for large logs. The API pool is the SQLAlchemy default with `pool_pre_ping`. There is no horizontal worker partition in Compose.
