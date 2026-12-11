# Deployment

Nothing in this repository deploys itself. Do not run `vercel deploy` from these instructions. Creating the Vercel, Neon, and Cloudflare accounts, and confirming Vercel Hobby public-demo eligibility, is a separate operator step.

## Project layout

Link the Vercel project at the repository root. `vercel.json` declares two services:

| Service | Root | What it runs |
|---|---|---|
| `frontend` | `frontend/` | Public Next.js application |
| `api` | `backend/` | Private FastAPI function, entrypoint `app.main:app` |

The FastAPI service is not on the public internet. The frontend binding injects `BACKEND_URL`. Next.js server routes under `frontend/src/app/api/v1/` call that URL. The browser only calls the Next.js origin, so cookies stay first-party and the database URL is never sent to the browser.

Local `API_INTERNAL_URL` is used when `BACKEND_URL` is unset. It must not be the Next.js origin.

`frontend/vercel.json` is not the project configuration. A project rooted only in `frontend/` would build Next.js and would not include the Python function.

## Function duration

Hobby functions stop at 300 seconds. `vercel.json` sets `maxDuration` to 300 on `backend/app/main.py`. That setting belongs to the Python function. The Next.js continuation route also exports `maxDuration = 300` and aborts its own fetch at 240 seconds. Ordinary API proxy calls abort at 8 seconds. The event stream is a separate route: the Python generator ends after about 19 seconds, and the Next.js events route allows 25 seconds, then the browser reconnects.

A continuation that is killed at the limit does not hold the run forever. The claim lease expires and a later continuation reclaims it. Do not treat 300 seconds as unlimited or guaranteed.

## Production configuration

Set these on the FastAPI service. Do not put secret values in the repository.

| Name | Requirement |
|---|---|
| `APP_ENV` | `production` |
| `SECRET_KEY` | At least 32 characters, not a development default |
| `DATABASE_URL` | Neon direct host, TLS required, hostname must not contain `-pooler` |
| `DATABASE_URL_POOLED` | Optional. Neon transaction-pooler host for ordinary SQLAlchemy sessions. Same database name and TLS. Not used for locks, migrations, or checkpoints |
| `COOKIE_SECURE` | `true` |
| `SEED_DEMO` | `false` |
| `CORS_ORIGINS` | The public Next.js origin, no trailing slash |
| `STORAGE_BACKEND` | `s3`. Production rejects `local` |
| `STORAGE_S3_ENDPOINT` | `https://` R2 endpoint |
| `STORAGE_S3_BUCKET` | Upload bucket, not the backup bucket |
| `STORAGE_S3_ACCESS_KEY_ID` | R2 access key |
| `STORAGE_S3_SECRET_ACCESS_KEY` | R2 secret |
| `STORAGE_S3_REGION` | R2 region |
| `LLM_PROVIDER` | `deterministic` |
| `GROQ_API_KEY` | Empty. Production rejects `groq` |
| `SENTINELOPS_STARTUP_MIGRATIONS` | Unset or `0`. Startup does not migrate |
| `REDIS_URL` | Omit. Hosted continuation does not need Redis |

`BACKEND_URL` is injected. Do not point it at the public site.

Production startup fails if the provider is not deterministic, cookies are insecure, demo data would be seeded, the database uses the Compose password, the host is a pooler, or TLS is missing. The error names the variable. It does not print the value.

Deterministic mode makes no model network call. It is the rules and scenario catalog. It is not a hosted LLM.

## Migrations

Run once per deploy, against the direct Neon URL, not on every function cold start:

```bash
cd backend
python -m app.migrate
```

The command takes advisory lock `(1397705985, 1)`. Run `docs/PREFLIGHT.sql` against a copy of the database before any future unique index. Revision `0007` does not add those indexes.

## Local Compose

`docker compose up --build` still starts Postgres, Redis, the API, and the ARQ worker. That worker is for the local machine. The hosted function does not depend on it. Development may set `LLM_PROVIDER=groq`. Production must not.

## Still unverified

- A real upload to the intended R2 bucket.
- Vercel Hobby eligibility for a public multi-user demo.
- A deployment. This repository has not been deployed by this change.
