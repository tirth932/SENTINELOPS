# Deployment

Nothing in this repository deploys itself. Push and hosting are manual.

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
- `DATABASE_URL` — `postgresql+asyncpg://...`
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

Production startup refuses a development `SECRET_KEY`, `COOKIE_SECURE=false`, `SEED_DEMO=true`, the Compose database password, and `LLM_PROVIDER=groq` with an empty key. See `docs/OPERATIONS.md` for backups, worker states, and the release workflow. That workflow builds an image and does not deploy.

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
