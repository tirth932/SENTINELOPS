# SentinelOps

SentinelOps is an incident-command desk. A person opens an incident, a LangGraph workflow investigates simulated telemetry with real tool calls, and a human approves or rejects any remediation before it runs.

The product is a monorepo:

- `frontend/` — Next.js App Router UI
- `backend/` — FastAPI, the arq worker, and the MCP server
- `infrastructure` is Docker Compose at the repo root
- `docs/` — architecture, schema, security, and operations

Telemetry in this repository is **simulated** and labelled as such. The investigation graph, approvals, audit log, and recovery check are real code paths over that data.

## Local demo

Requirements: Docker, Node 22+, and pnpm.

```bash
cp backend/.env.example backend/.env
docker compose up --build
cd frontend
pnpm install
pnpm dev
```

Open http://localhost:3000 and sign in with the seeded account:

- email: `demo@sentinelops.dev`
- password: `SentinelDemo!2026`

`LLM_PROVIDER` defaults to `deterministic` in Compose so the demo runs with no API key. To use Groq, set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `backend/.env`, then recreate the API and worker. The key stays on the server. If Groq is selected and the key is empty, the API falls back to deterministic mode and the settings page says so.

## What a run does

1. The API stores the incident. Local Compose enqueues an ARQ job. A hosted deployment continues it with `POST /continuation`.
2. The worker runs the LangGraph graph and checkpoints to Postgres.
3. Specialist agents call the tool registry (logs, metrics, traces, deploys, health, history, runbooks).
4. A verifier can accept a cause, ask for one more round, or stop with insufficient evidence.
5. A planner dry-runs a remediation. The graph interrupts until a person approves, rejects, or requests changes.
6. An approved action mutates the simulator. Recovery is checked by reading health again, not by trusting the tool result.
7. A policy gate writes memory. Procedures are not written automatically.

## Architecture

```mermaid
flowchart LR
  browser[Browser] --> next[Next.js]
  next --> api[FastAPI]
  api --> pg[(PostgreSQL)]
  api --> r2[R2 or local disk]
  worker[Local ARQ worker] --> pg
  worker --> redis[(Redis)]
  api --> redis
```

Local Docker Compose runs the API, one ARQ worker, Redis, and Postgres. The worker and the continuation endpoint both call `execute_claimed_run`. A hosted deployment does not run that worker. The browser posts continuation only when `needs_continuation` is true. GET stays read-only.

Human answers and approval decisions are rows in Postgres. The graph thread id remains the run id. The checkpoint decides whether the next step is `Command(resume=...)` or a recovery continue. A mismatch fails the run instead of guessing.

## Deployment shape

The Vercel project root is the repository root. `vercel.json` defines two services:

- `frontend/` is the public Next.js service. The browser talks only to it.
- `backend/` is a private FastAPI Python function. The entrypoint is `app.main:app`, the existing application. Vercel injects its URL as `BACKEND_URL` for Next.js server code. Local development uses `API_INTERNAL_URL` when `BACKEND_URL` is unset.

There is no public FastAPI route and no always-on hosted worker. `POST /api/v1/incidents/{id}/continuation` runs the claimed work inside the Python function. The function `maxDuration` is 300 seconds, which is the Vercel Hobby maximum. The Next.js continuation proxy waits 240 seconds. A function that is stopped at that limit leaves an expired claim; the next continuation reclaims it. This is a limit, not a guarantee that every investigation finishes.

Local Docker Compose is separate. It still runs Postgres, Redis, the API, and the ARQ worker. Do not remove that path for hosted deploys.

Database: `DATABASE_URL` is the Neon direct host. Session advisory locks, Alembic, and the LangGraph checkpointer use it, because the checkpointer holds one autocommit connection and uses pipelines. `DATABASE_URL_POOLED`, when set, is only the SQLAlchemy engine for short transactions. Production also requires TLS (`sslmode=require`, `verify-ca`, or `verify-full`). Objects: Cloudflare R2. A live upload to R2 has not been verified in this repository.

Do not put the Neon pooler hostname in `DATABASE_URL`. Leave `DATABASE_URL_POOLED` empty for Compose. Production and Vercel do not run Alembic on startup. Apply revisions once per deploy with:

```bash
cd backend
python -m app.migrate
```

That command takes the reserved advisory lock `(1397705985, 1)` and exits if the lock is busy. It does not print the database URL. Development Compose still migrates when the API process starts. Set `SENTINELOPS_STARTUP_MIGRATIONS=0` to disable that.

Production requires `LLM_PROVIDER=deterministic`. Groq is rejected, and an empty `GROQ_API_KEY` is valid. Deterministic mode does not call a model API. It uses the rules and scenario catalog already in the repository. It is not a substitute for a hosted model, and a real incident can still pause for a follow-up or finish as `needs_evidence`.

## Free-tier limits

These are quotas, not a promise that the services stay free or that execution is unlimited.

- Vercel Hobby: personal, non-commercial use must be confirmed against the current Vercel terms before a public multi-user demo. That eligibility has not been confirmed for this project. Function duration on Hobby is capped at 300 seconds. Past the included allowance, the deployment pauses.
- Neon free: compute hours and storage are capped. This app uses a pool of one connection on production instances and closes the checkpointer after a continuation.
- Cloudflare R2 free allowance: storage and operation counts are capped. Uploads are limited here to 10 MB and 20 prepared uploads per organization per day. Live R2 interoperability is still unverified.
- Redis is not required for hosted continuation. Local Compose still requires Redis.

## Environment

Copy `backend/.env.example` and `frontend/.env.example`. Placeholders only. Never commit real keys.

Required on the FastAPI service: `APP_ENV`, `SECRET_KEY`, `DATABASE_URL`, `COOKIE_SECURE`, `SEED_DEMO`, `CORS_ORIGINS`, `STORAGE_BACKEND`, `LLM_PROVIDER`. Redis is not required for continuation. `SENTINELOPS_STARTUP_MIGRATIONS` stays unset or `0` in production; the function does not migrate on startup.

Required for Neon: `DATABASE_URL` using the direct hostname and `sslmode=require`. `DATABASE_URL_POOLED` is optional and must use the `-pooler` hostname when set.

Required for R2: `STORAGE_BACKEND=s3`, `STORAGE_S3_ENDPOINT`, `STORAGE_S3_BUCKET`, `STORAGE_S3_ACCESS_KEY_ID`, `STORAGE_S3_SECRET_ACCESS_KEY`, `STORAGE_S3_REGION`. Production rejects `STORAGE_BACKEND=local`.

`LLM_PROVIDER=deterministic` in production. Leave `GROQ_API_KEY` empty. Development may still set `LLM_PROVIDER=groq`.

The browser talks only to Next.js. `BACKEND_URL` is injected by the service binding. `API_INTERNAL_URL` is the local override. Neither value is sent to the browser.

## Security

Sessions are httpOnly cookies. Mutations require a CSRF header. Queries are scoped by organization. Object keys are chosen by the API and must stay under `orgs/{org_id}/`. Presigned uploads sign the content type and length. Completion checks size and type. A checksum is checked only when R2 returns one. This repository does not print secrets.

## Known limits

LangGraph checkpoint writes are fenced by the claim token. A stale claim cannot commit a newer checkpoint. Direct uploads are not magic-byte checked until extraction reads the object. The in-memory tool catalog is rebuilt from Postgres `sim_mutations` plus the deterministic scenario catalog. Unique indexes for one open run and one upload evidence row are documented in the preflight file and are not in revision `0007`.

Event updates are a short server-sent stream of about 19 seconds. The browser reconnects with `Last-Event-ID`. The incident page also polls. The stream does not start an investigation. Vercel Hobby public-demo eligibility and a live R2 upload still have to be confirmed outside this repository.

## Tests

Backend unit tests do not need a running database:

```bash
cd backend
python -m pip install -e ".[dev]"
pytest -q
```

The runtime image does not contain pytest. For an in-container run, use `docker compose -f docker-compose.yml -f docker-compose.dev.yml`.

Frontend:

```bash
cd frontend
pnpm exec tsc --noEmit
pnpm lint
pnpm exec playwright test
```

See `docs/TESTING.md` and `docs/KNOWN_LIMITATIONS.md`.
