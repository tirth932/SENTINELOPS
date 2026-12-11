# Staging deployment

This document describes the intended public staging shape. It does not create accounts, change DNS, or deploy. Nothing here has been deployed to Vercel, Neon, or Cloudflare.

Render is not part of this deployment. There is no hosted ARQ worker and no hosted Redis.

## Architecture

```mermaid
flowchart LR
  browser[Browser] --> nextApp[Next.js on Vercel]
  nextApp -->|BACKEND_URL| api[FastAPI Python function]
  api --> neon[Neon direct host]
  api --> r2[Cloudflare R2]
```

The Vercel project root is the repository. `vercel.json` builds `frontend/` as the public Next.js service and `backend/` as a private FastAPI function (`app.main:app`). Next.js server routes proxy `/api/v1` to `BACKEND_URL`. The browser never receives that URL or the database credentials.

Continuation runs inside the Python function. The function stops at the Hobby maximum of 300 seconds. The proxy waits 240 seconds. An expired claim is reclaimed by the next continuation. Local Docker Compose still runs Redis and an ARQ worker; that pair is not required on Vercel.

## Providers

- Vercel Hobby for Next.js and the FastAPI function. Confirm current Hobby terms before a public multi-user demo. That confirmation has not been done. Function duration is capped at 300 seconds.
- Neon for Postgres. Use the direct hostname. The hostname must not contain `-pooler`, because session advisory locks do not survive the transaction pooler. Require TLS.
- Cloudflare R2 for uploads. Live interoperability with the intended bucket has not been verified. Do not use the backup bucket for evidence.

Do not add a paid Redis plan for the hosted path.

## Frontend

Set the Vercel project to the repository root, not `frontend/`. Public traffic is rewritten to the frontend service. The frontend binding supplies `BACKEND_URL`. For local `pnpm dev`, set `API_INTERNAL_URL=http://localhost:8000` and leave `BACKEND_URL` unset.

## API function

The Python entrypoint is the existing `app` in `backend/app/main.py`. Do not create a second FastAPI application. Dependencies come from `backend/pyproject.toml`. Python is 3.12. Tests, scenarios, and virtual environments are excluded from the function bundle. The standard bundle limit is 500 MB uncompressed.

`maxDuration` for `app/main.py` is 300. Do not raise it above the Hobby maximum.

Production sets `LLM_PROVIDER=deterministic` and leaves `GROQ_API_KEY` empty. The process rejects any other provider before it serves traffic and does not construct a Groq client. Deterministic mode does not call a model. It is not equivalent to a hosted LLM.

## Database

Copy the Neon direct connection string into the FastAPI service environment. It uses `sslmode=require` and a hostname without `-pooler`. The production pool is one connection.

Apply migrations once per deploy:

```bash
cd backend
python -m app.migrate
```

The function does not run Alembic on startup. `VERCEL` and `APP_ENV=production` both skip that path.

Neon free compute and storage are capped. An always-open connection can spend the allowance. This function closes the checkpointer after a continuation. Re-check the current Neon free limits before relying on them.

## Objects

Set `STORAGE_BACKEND=s3` and the `STORAGE_S3_*` variables to the upload bucket. The endpoint must be `https`. Production rejects `local` and `http://`. Completion checks size, content type, and the object key. A live presigned upload to R2 is still an open verification step.

## Events

`GET /api/v1/incidents/{id}/events` is read-only. The Python stream ends after about 19 seconds. The Next.js events route allows 25 seconds and does not use the 8-second catch-all proxy. The browser reconnects with `Last-Event-ID`. The page also polls the incident. The stream does not start or continue an investigation.

## Environment names

Set the FastAPI variables from `docs/DEPLOYMENT.md`. Set no secret in a `NEXT_PUBLIC_` variable. `REDIS_URL` is not required.

## Migrations, health, and rollback

`GET /api/v1/health` does not check Postgres. `GET /api/v1/ready` does. If a migration fails, do not start serving the new revision. Restore the previous Vercel deployment and leave the database at the last successful Alembic revision. Do not point Alembic at the pooler.

## What this file does not prove

Hobby public-demo eligibility, a completed R2 upload, and an actual Vercel deployment are outside this repository.
