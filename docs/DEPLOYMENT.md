# Deployment

Nothing in this repository deploys itself. Push and hosting are manual.

Provider choices, environment values, and the staging sequence are in `docs/STAGING_DEPLOYMENT.md`. Creating those accounts and deploying them is a separate operator step.

## Frontend on Vercel

Set the project root to `frontend/`. `frontend/vercel.json` selects pnpm and `next build`.

Environment:

- `API_INTERNAL_URL` — private URL of the FastAPI service, for example `https://api.example.com`

The browser never calls that host directly. Session cookies are set by the Next.js proxy response.

## Backend

Run three processes from the same image:

- `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- `arq app.worker.WorkerSettings`
- `python -m app.mcp_server` on a private port

Required services: Postgres 16 with pgvector, and Redis.

Required environment (see `backend/.env.example`):

- `APP_ENV=production`
- `SECRET_KEY` — long random value
- `DATABASE_URL` — `postgresql+asyncpg://...`, or a hosted `postgresql://...?sslmode=require`
- `REDIS_URL`
- `CORS_ORIGINS` — the public Next.js origin
- `COOKIE_SECURE=true`
- `SEED_DEMO=false` (also ignored when `APP_ENV=production`)
- `LLM_PROVIDER` — `deterministic` or `groq`
- `GROQ_API_KEY` and `GROQ_MODEL` when using Groq
- `EMBEDDING_BACKEND` — `hash` or `fastembed`

The API applies Alembic on startup. The worker creates LangGraph checkpoint tables on startup.

OpenTelemetry instruments FastAPI only when `OTEL_ENABLED=true`. Langfuse is used when its public key, secret key, and host are set. Both are off by default.

## Health

- `GET /api/v1/health` — process is up. Returns `version`, `git_sha`, and `environment`. `git_sha` is empty unless the image was built with `--build-arg GIT_SHA`.
- `GET /api/v1/ready` — database, Redis, and the upload directory answer. HTTP 503 when any of them does not.

Production startup refuses a development `SECRET_KEY`, `COOKIE_SECURE=false`, `SEED_DEMO=true`, the Compose database password, and `LLM_PROVIDER=groq` with an empty key. It also refuses an `http://` object-storage or backup endpoint. See `docs/OPERATIONS.md`, `docs/DISASTER_RECOVERY.md`, and `docs/INCIDENT_RESPONSE.md`.

## Environments

Use a different secret, database, Redis, upload location, and provider key for each environment. Do not point staging at the production database.

| Environment | APP_ENV | COOKIE_SECURE | SEED_DEMO | Data |
| --- | --- | --- | --- | --- |
| Development | development | false on local HTTP | true is allowed | Compose volumes on the workstation |
| CI | development | false | false in the image health job | Job-local Postgres and Redis. Ports are on the runner, not a public host |
| Staging | production | true | false | A database, Redis, and bucket that are not production |
| Production | production | true | false | The operator's database, Redis, and bucket |

The frontend stays on Vercel, or any Next.js host, with `API_INTERNAL_URL` set to that environment's API. The API and the ARQ worker are long-running processes. Do not put the worker on a serverless function.

There is no staging host configured in this repository. Building images and writing this file does not deploy one.

## Release

`.github/workflows/release.yml` is manual. It tags `ghcr.io/<owner>/sentinelops-api` with the git SHA and `0.1.0`, then pushes. It does not deploy, and a pull request cannot start it.

```bash
docker build --target runtime -t sentinelops-api:0.1.0 --build-arg GIT_SHA="$(git rev-parse HEAD)" backend
```

## Rollback

Run the previous image tag if the new process fails its health check before a migration commits. If Alembic already ran, the previous image may not match the schema. Restore the pre-migration dump into a new database, or add a forward migration. Do not expect an image rollback to undo the database.

## Staging commands when a host exists

These commands were not run here. They need a registry login, a Postgres 16 service with pgvector, Redis, and a place for uploads.

```bash
docker compose -f docker-compose.yml up -d postgres redis api worker
curl -fsS https://<staging-api>/api/v1/health
curl -fsS https://<staging-api>/api/v1/ready
```

Then sign in with a staging user, upload a synthetic log, start an investigation, ask a follow-up, and restart the worker. Do not use customer data.

## Release checklist

- `SECRET_KEY` rotated and not the development default
- `COOKIE_SECURE=true` and HTTPS on the public origin
- demo seed disabled
- `GROQ_API_KEY` present only in the secret store
- MCP port not exposed publicly
- pytest green three times
- Playwright green, including the overflow check
- `pnpm build` succeeds
- `ruff check` clean
- dependency audit reviewed
- `docs/KNOWN_LIMITATIONS.md` still matches the build
