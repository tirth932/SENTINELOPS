# Staging deployment

This document prepares a public staging environment. It does not create cloud accounts, change DNS, or deploy the application. Nothing in the repository has been deployed to Vercel, Render, Neon, or Cloudflare by writing this file.

## 1. Architecture overview

```mermaid
flowchart LR
  browser[Browser] --> vercel[Vercel Next.js]
  vercel -->|API_INTERNAL_URL| api[Render API]
  api --> neon[Neon Postgres]
  api --> kv[Render Key Value]
  worker[Render ARQ worker] --> neon
  worker --> kv
  api --> r2[Cloudflare R2]
  worker --> r2
```

The browser talks only to Next.js. `frontend/src/app/api/v1/[...path]/route.ts` proxies `/api/v1` to `API_INTERNAL_URL` and copies `Set-Cookie` onto the Next.js response. Session cookies stay on the Vercel origin. There is no `NEXT_PUBLIC_API_BASE_URL`.

The API and the worker are two processes from the same image:

- `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- `arq app.worker.WorkerSettings`

LangGraph checkpoints are rows in Postgres. Redis holds the ARQ queue and the shared rate-limit window. Uploads and backup dumps use the existing S3 client when `STORAGE_BACKEND=s3` and `BACKUP_S3_BUCKET` are set. MCP (`python -m app.mcp_server`, port 8001) stays off the public staging diagram.

Local Compose assumptions that change for this layout: service DNS names `postgres` and `redis`, unpublished database ports, `COOKIE_SECURE=false`, a disk directory as the only copy of evidence, and one machine running both processes. The API and the worker must share the same Redis. If Redis is down, rate limits fall back to memory inside each process.

## 2. Provider selection

| Provider | Role | Runtime | Worker | Postgres | Redis | Storage | Free tier | Restriction that matters here | Cold start | Estimated monthly cost | Complexity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Vercel Hobby | Next.js | Node | No | No | No | Build cache only | Yes | Serverless execution limits | On the first request after idle | $0 | Low. Root is `frontend/` |
| Render web, Free | FastAPI | Docker | No | No | No | Ephemeral disk | Yes, 750 instance hours | Sleeps after 15 idle minutes. 512 MB | After sleep | $0 | Low |
| Render worker, Starter | ARQ | Docker | Yes, stays up | No | No | Ephemeral disk | No worker free tier | 0.5 CPU, 512 MB | None while the plan is paid | $7 | Low. Same image, different command |
| Neon Free | Postgres 16 + pgvector | Managed | n/a | Yes, data persists | No | 1 GB per project | Yes | 100 CU-hours. Scale to zero cannot be disabled. Direct connections required | A few hundred milliseconds after 5 idle minutes | $0 until the CU-hour cap | Medium. SSL URL rewrite is in the app |
| Render Postgres Free | Postgres | Managed | n/a | Yes, until expiry | No | 1 GB, no backups | Yes | Deleted after 30 days plus a 14-day grace period | Maintenance restarts | $0 | Low, then the data is gone |
| Supabase Free | Postgres + pgvector | Managed | n/a | Yes | No | Project storage cap | Yes | Project pauses, and the pooler is a poor fit for the checkpointer | After pause | $0 | Medium |
| Render Key Value Free | Redis protocol | Managed | n/a | No | Yes | 25 MB memory, no disk | Yes | Restarts drop every key. Default eviction is `allkeys-lru` | Restart by the platform | $0 | Low if the policy is `noeviction` |
| Upstash Redis Free | Redis protocol over TLS | Managed | n/a | No | Yes | 250 MB | Yes, 500,000 commands | Commands fail after the monthly cap. An ARQ poller exceeds it | None | $0, then errors. PAYG is $0.20 per 100,000 commands | Low to connect, expensive to poll |
| Cloudflare R2 | Object storage | S3 API | n/a | No | No | Operator's bucket | Existing account | Path-style SigV4 client. Region `auto` | None | Operator's existing R2 bill | Low once keys exist |

Chosen layout:

- Vercel Hobby for the frontend.
- Render Free web service for the API. A cold start after 15 idle minutes is acceptable for staging HTTP. An investigation must not run in that sleeping process.
- Render Starter background worker for ARQ. This is the one paid service, because a sleeping worker drops a running investigation and Render has no free worker.
- Neon Free for Postgres. Data remains when the free compute allowance is spent. Render free Postgres expires. Use the direct hostname, the one without `-pooler`, so Alembic and the LangGraph saver keep a real session.
- Render Key Value Free for Redis, with maxmemory policy `noeviction`. Upstash free rejects traffic once the poller passes 500,000 commands. Queue contents can disappear on a Key Value restart; `recover_stuck_runs` requeues unfinished work from Postgres.
- The operator's existing Cloudflare R2 bucket, through `STORAGE_S3_*` and `BACKUP_S3_*`. The repository has no account id, bucket name, or key.

Estimated staging cost is $7 per month for the worker. The other chosen services are $0 until a free-tier cap is hit. Prices were read from vendor pages in December 2026 and can change.

## 3. Vercel frontend deployment

The frontend is Next.js 16.4.6 with the App Router (`frontend/src/app`). `frontend/vercel.json` sets:

- Install command: `pnpm install --frozen-lockfile`
- Build command: `pnpm build`
- Framework: `nextjs`

Vercel project settings:

- Root Directory: `frontend`
- Framework Preset: Next.js
- Node.js: a current 20.x or 22.x LTS
- Output: the default Next.js output. Do not set `output: "export"`.
- Environment variable: `API_INTERNAL_URL` = the public HTTPS origin of the Render API, with no trailing slash. Mark it server-side. Do not add a `NEXT_PUBLIC_` copy. The browser never receives the backend host from this variable.

`frontend/src/proxy.ts` protects app routes with the `so_session` cookie. The proxy forwards the cookie, the `x-csrf-token` header, and the request body. Authentication stays on the FastAPI session. File uploads go through the same proxy as multipart bodies. Keep the Vercel function body limit at or above the API's 10 MB upload cap.

Production build command, from `frontend/`:

```bash
pnpm install --frozen-lockfile
pnpm build
```

## 4. Backend deployment

The runtime image is `backend/Dockerfile`, target `runtime`. It installs the package, runs as uid 10001 after the entrypoint prepares `/data/uploads`, and exposes port 8000.

```bash
docker build --target runtime -t sentinelops-api:staging --build-arg GIT_SHA="$(git rev-parse HEAD)" backend
```

Render web service:

- Environment: Docker. Build context `backend/`, or deploy a GHCR image from the release workflow.
- Command: leave the image command, `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Port: 8000. If the platform sets `PORT`, `backend/docker-entrypoint.sh` rewrites `--port` for a command that starts with `uvicorn`.
- Health check path: `/api/v1/health`
- Instance type: Free for staging HTTP.
- Region: the same region as Key Value and, when a choice exists, close to the Neon region.

`APP_ENV=production` refuses a short or default `SECRET_KEY`, `COOKIE_SECURE=false`, `SEED_DEMO=true`, a URL containing `sentinel:sentinel@`, Groq without `GROQ_API_KEY`, and an `http://` storage or backup endpoint. Leave `OTEL_ENABLED` false unless a collector is configured. The entrypoint still creates a local upload directory. With `STORAGE_BACKEND=s3` that directory is not the durable copy.

The API process applies Alembic on startup. A failed migration stops the process before it serves traffic.

## 5. PostgreSQL setup

Create a Neon project and a database. Enable the extension if the migration role cannot create it itself:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

`backend/alembic/versions/0001_initial.py` also runs that statement. The role in `DATABASE_URL` needs permission to create the extension on a fresh database.

Copy the **direct** connection string into the host secret store. It looks like `postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require`. The hostname must not contain `-pooler`. The pooler is for short transactions from many clients. Alembic and `AsyncPostgresSaver` need a session connection.

The application accepts that string or an existing `postgresql+asyncpg://` string. A password that is percent-encoded stays intact. Alembic escapes `%` before it stores the URL in its configuration parser. `derive_database_urls` in `backend/app/config.py` produces:

- API and SQLAlchemy: `postgresql+asyncpg://...?ssl=require` (asyncpg's `ssl` argument)
- Alembic: `postgresql+psycopg://...?sslmode=require`
- LangGraph checkpointer: `postgresql://...?sslmode=require`

`channel_binding` stays on the psycopg URLs. It is removed from the asyncpg URL because that driver rejects the keyword. Local Compose URLs without a query string are unchanged.

Neon Free compute scales to zero after 5 minutes without a connection, and that setting cannot be turned off. The API opens the LangGraph saver for recovery and closes it before it serves traffic. The worker holds one checkpointer connection from startup until shutdown, so the compute stays awake while the worker process runs. That connection is the safe lifecycle: checkpoints stay available for the in-flight investigation, and shutting the worker down releases it. Do not move the saver to the Neon pooler. Suspending the worker is what lets the compute scale to zero. The free allowance is 100 CU-hours per project per month, about 16 days at 0.25 CU while the worker stays up. After that, Neon suspends compute and keeps the data. Queries fail until the next billing period or a paid plan. Storage on the free plan is 1 GB per project. History for instant restore is 6 hours.

The SQLAlchemy pool uses `pool_pre_ping`. Two long-running processes stay well under the direct connection cap (about 105 usable connections at 0.25 CU).

Backups of this database are the checksummed `pg_dump` flow in section 15, plus Neon's own 6-hour history. A restore target is a new database. The primary URL is never the restore target.

## 6. Redis setup

Create one Render Key Value instance in the same region as the API and the worker.

- Plan: Free for staging (25 MB, 50 connections, no disk persistence).
- Maxmemory policy: `noeviction`. The default `allkeys-lru` can evict queue keys.
- Persistence: off on the free plan. A restart, a maintenance window, or an upgrade deletes every key. In-flight ARQ payloads are then gone. Postgres still has the investigation rows, and the worker startup calls `recover_stuck_runs`.
- Access: the private Render URL when the API and worker are in the same region. `REDIS_URL` must start with `redis://` or `rediss://`.

Rate-limit keys and the metrics counters live in this instance. Their loss resets windows and counters. It does not delete investigations.

Paid Key Value ($10 for 256 MB with disk persistence) is the step up when a restart must keep queued payloads. Upstash remains protocol-compatible (`rediss://`) and is a poor fit for this poller on the free command cap.

## 7. ARQ worker deployment

Create a Render Background Worker on the Starter plan ($7, 0.5 CPU, 512 MB). Use the same image and the same environment as the API, including `DATABASE_URL`, `REDIS_URL`, and the storage variables.

Command:

```text
arq app.worker.WorkerSettings
```

`WorkerSettings` registers `run_investigation`, `resume_investigation`, and `process_attachment`. `max_tries` is 1. `max_jobs` is 4. `job_timeout` is `RUN_TIMEOUT_SECONDS` (default 180). Job ids are `run:{id}`, `attachment:{id}`, and `run:{id}:resume`.

On startup the worker opens the Postgres checkpointer and requeues unfinished runs. Every 60 seconds it reconciles attachments without opening the checkpointer: `uploaded` rows and `processing` rows whose extract lock is free, including rows newer than `RUN_TIMEOUT_SECONDS`. A live extract holds a Postgres advisory lock, so a second worker does not start a copy. The enqueue uses the job id `attachment:{id}`. On shutdown the reconcile task stops first, then the worker marks in-flight attachments `uploaded` and enqueues them. A Redis error is logged. The row stays recoverable and a later pass enqueues it again. Do not run these functions as Vercel serverless functions.

Logs are the same structured logs as the API, with the service name `sentinelops-worker`. A worker heartbeat is visible to the API metrics scrape while Redis is reachable.

## 8. Cloudflare R2 configuration

The repository does not contain an R2 account id, bucket, or key. Point the existing client at a bucket the operator already has. Create the bucket in the Cloudflare dashboard if it does not exist yet. Put the credentials in the Render secret store for both the API and the worker. Do not commit them and do not put them in `NEXT_PUBLIC_` variables.

Evidence:

```text
STORAGE_BACKEND=s3
STORAGE_S3_ENDPOINT=https://<accountid>.r2.cloudflarestorage.com
STORAGE_S3_BUCKET=<evidence-bucket>
STORAGE_S3_ACCESS_KEY_ID=<access key id>
STORAGE_S3_SECRET_ACCESS_KEY=<secret>
STORAGE_S3_REGION=auto
```

Backups use a second set so a storage-key rotation does not have to share the evidence key:

```text
BACKUP_S3_ENDPOINT=https://<accountid>.r2.cloudflarestorage.com
BACKUP_S3_BUCKET=<backup-bucket-or-same-bucket>
BACKUP_S3_ACCESS_KEY_ID=<access key id>
BACKUP_S3_SECRET_ACCESS_KEY=<secret>
BACKUP_S3_REGION=auto
BACKUP_RETENTION_DAYS=7
```

The client is path-style SigV4 (`backend/app/s3.py`). Backup upload checks the bucket with `HEAD` before it tries to create one. HTTP 409 means the bucket already exists. HTTP 403 and connection failures still fail the upload. Production rejects an `http://` endpoint. Object keys for uploads are `{org_id}/{incident_id}/{attachment_id}{ext}`. Keys that are absolute or contain `..` are rejected. Switching `STORAGE_BACKEND` does not copy objects that are already on a disk volume.

R2 compatibility of this client (region `auto`, checksum headers, path style) has not been executed against a live bucket in this repository. Treat the first staging upload and the first backup upload as the compatibility test.

## 9. Environment variable reference

Set these on the Render API and the Render worker. Set only `API_INTERNAL_URL` on Vercel.

| Variable | Where | Staging value |
| --- | --- | --- |
| `APP_ENV` | API, worker | `production` |
| `SECRET_KEY` | API, worker | 32 or more random characters, not a development default |
| `DATABASE_URL` | API, worker | Neon direct URL |
| `REDIS_URL` | API, worker | Render Key Value URL |
| `CORS_ORIGINS` | API | Exact Vercel origin, `https://<project>.vercel.app`, no trailing slash |
| `COOKIE_SECURE` | API | `true` |
| `SEED_DEMO` | API | `false` |
| `API_INTERNAL_URL` | Vercel only | `https://<render-api-host>` |
| `STORAGE_BACKEND` | API, worker | `s3` |
| `STORAGE_S3_*` | API, worker | Section 8 |
| `BACKUP_S3_*` | API, worker | Section 8 |
| `LLM_PROVIDER` | API, worker | `deterministic`, or `groq` when `GROQ_API_KEY` is set in the secret store |
| `EMBEDDING_BACKEND` | API, worker | `hash` unless the image was built with the embeddings extra |
| `GIT_SHA` | image build | The `GIT_SHA` build arg. Empty means `/health` reports `unknown` |
| `PORT` | API | Optional. The entrypoint applies it only to uvicorn |

`GROQ_API_KEY`, S3 secrets, `DATABASE_URL`, and `REDIS_URL` stay in the host secret store. Logs redact `database_url` and values whose names end in `_secret` or contain `api_key`.

## 10. GitHub Actions configuration

`.github/workflows/ci.yml` runs on push and pull request with `contents: read`. It runs Ruff, mypy, unit tests, pip-audit, the secret scan, integration tests, a backup restore, frontend typecheck, ESLint, Vitest, the Next.js build, pnpm audit, an image build, Compose config, a container health check, Trivy, and Playwright. It does not deploy.

`.github/workflows/release.yml` is `workflow_dispatch` only, with `contents: read` and `packages: write`. It builds `ghcr.io/<owner>/sentinelops-api` tagged with the git SHA and `0.1.0`, scans it, and pushes. It does not deploy, and a pull request cannot start it.

No personal access token is required beyond the `GITHUB_TOKEN` those workflows already use. This change adds no deploy job. GitHub Actions has not been executed from this workstation.

## 11. Database migrations

The API entrypoint process runs `alembic upgrade head` before it serves requests. The worker creates LangGraph checkpoint tables when it opens the saver. Apply migrations by starting the API against the direct Neon URL. Do not point Alembic at the pooler hostname.

A failed migration prevents the API from booting. Image rollback does not reverse an applied revision. Tested downgrades in this codebase are `0005` to `0004` and `0004` to `0003`. The `0002` downgrade is not a full reverse. After a migration has committed, restore a dump taken before that migration into a new database, or add a forward migration.

## 12. Health checks

- `GET /api/v1/health` returns 200 with `status`, `service`, `version`, `git_sha`, and `environment`. It does not check Postgres or Redis. Use it as the Render liveness path.
- `GET /api/v1/ready` returns 200 when Postgres, Redis, and storage all answer. It returns 503 otherwise, with boolean fields and `rate_limit_backend` (`redis` or `memory`). It does not return a connection string.
- `GET /api/v1/metrics` is unauthenticated Prometheus text with low-cardinality counters. It has no user, organization, or incident labels.
- `GET /api/v1/diagnostics` requires a session and returns an allow-list.

`/health` and `/ready` are public. They expose the environment name and whether dependencies answer. They do not expose secrets.

## 13. Staging smoke tests

Run these after a real deploy. They have not been run against a hosted staging service.

1. `GET /api/v1/health` returns 200 and the expected `git_sha`.
2. `GET /api/v1/ready` returns 200 with `database`, `redis`, and `storage` true.
3. Open the Vercel origin, register a staging user, and confirm the browser only calls the Vercel host.
4. Create an incident, upload a synthetic file under 10 MB, and confirm the object key exists in R2 under that organization id.
5. Start an investigation. The worker log shows the job, and the UI reaches a terminal state.
6. Restart the worker during a second run. The run resumes or is requeued, and a second report is not written for the same completed run.
7. Upload one backup with `python -m app.backup upload` and confirm the object and the `.sha256` object exist. Do not restore it over the staging database.

Record the URL, the time, and the result in a new file under `backend/scenarios/results/`. Leave historical result directories unchanged.

## 14. Rollback procedure

1. If the new API fails `/health` before Alembic commits, deploy the previous image tag on the API and the worker.
2. If Alembic has already committed, keep the new schema. Restore the pre-migration dump into a new database and point `DATABASE_URL` at that database, or ship a forward migration.
3. Vercel keeps previous deployments. Promote the previous deployment from the Vercel dashboard if the frontend build is the part that failed. `API_INTERNAL_URL` stays pointed at the API you intend to serve.
4. A Redis restart needs no restore. Restart the worker so `recover_stuck_runs` can requeue.

## 15. Backup and restore procedure

From a trusted host that has `pg_dump` and the staging `DATABASE_URL`:

```bash
ops/backup_postgres.sh
python -m app.backup upload PATH_TO_DUMP --revision ALEMBIC_REVISION
```

The upload writes a partial object, copies it into place after the checksum matches, and writes a `.sha256` object. A failed upload deletes the partial object. Retention does not delete the newest good backup.

Restore into a database that is not the one in `DATABASE_URL`:

```bash
python -m app.backup restore --key OBJECT_KEY --dest PATH --target sentinelops_restore
ops/restore_postgres.sh PATH
```

`assert_safe_target` refuses a target equal to the source database. Practice this against a Neon branch or a second database. Do not run it against the staging primary.

## 16. Cost monitoring

- Render worker: $7 per month while the Starter instance exists. Suspend the worker in the dashboard when staging is idle if that bill should stop. Suspended workers do not process investigations.
- Render API: watch the workspace's 750 free instance hours. A sleeping service consumes hours only while it is awake. If the hours run out, Render suspends free web services until the next month.
- Neon: watch CU-hours. An always-connected worker uses the 100 CU-hour allowance in about 16 days at 0.25 CU. The dashboard shows compute and storage. Data remains after suspension.
- Render Key Value: 25 MB. `noeviction` makes writes fail when the instance is full instead of deleting queue keys. That failure shows up as enqueue errors.
- R2: watch the existing Cloudflare bill for storage and Class A/B operations. This repository does not set a budget.
- Vercel Hobby: watch bandwidth and build minutes in the Vercel usage page.

## 17. Known limitations

- Staging is not deployed. This document is the procedure.
- The free API sleeps after 15 minutes. The Next.js proxy aborts that attempt after 8 seconds and returns HTTP 503 `api_unavailable`. That response does not retry inside the function and does not extend Vercel's execution limit. A later request can succeed after the API is awake. Neon compute may also be suspended if the worker is not running.
- Neon Free cannot stay awake for a full month while the worker holds a connection.
- Free Key Value loses the queue on restart. Recovery depends on Postgres rows.
- The R2 path has not been executed against Cloudflare in this repository.
- MCP is not part of staging.
- `/metrics` is public. Keep it free of high-cardinality labels, which the current renderer does.
- GitHub Actions and the GHCR push have not been executed from this workstation.
- An image rollback does not undo a committed migration.
