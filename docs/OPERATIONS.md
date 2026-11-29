# Operations

These commands were run against the Compose stack on this workstation. They are not a capacity plan.

## What runs where

The frontend is Vercel. `frontend/vercel.json` builds Next.js with pnpm. The browser calls the Next.js proxy, which uses `API_INTERNAL_URL`.

The backend is not tied to a cloud provider. Locally and in CI it is Docker Compose: Postgres 16 with pgvector, Redis 7, the API, the ARQ worker, and MCP on `127.0.0.1:8001`. Production is the same three processes plus Postgres and Redis, started by an operator. Nothing in this repository deploys itself.

`docker compose up` does not start backups. The backup container is on the `backup` profile.

## Configuration

Copy `backend/.env.example` to `backend/.env` for Compose. Development defaults are intentional.

`APP_ENV=production` refuses to start when any of these are true:

- `SECRET_KEY` is a development default, or shorter than 32 characters
- `COOKIE_SECURE` is false
- `SEED_DEMO` is true
- `DATABASE_URL` contains the Compose password `sentinel:sentinel`
- `LLM_PROVIDER=groq` and `GROQ_API_KEY` is empty

Development still allows `LLM_PROVIDER=groq` with an empty key. The API then uses the deterministic narrator.

`DATABASE_URL` must start with `postgresql+asyncpg://`. `REDIS_URL` must start with `redis://` or `rediss://`. Timeouts and rate limits must be greater than zero. `SESSION_TTL_HOURS` must be from 1 to 168. `MCP_PORT` must be from 1 to 65535.

Logs are JSON. Each line has a timestamp, level, service name, environment, and `error_category`. Request, incident, run, and organization ids are added when the code has them. Fields whose names contain a password, token, secret, API key, authorization header, or database URL are replaced with `[redacted]`. Counts such as `token_count` are kept.

## Health

Verified with the recreated API:

```text
curl -fsS http://localhost:8000/api/v1/health
curl -fsS http://localhost:8000/api/v1/ready
```

`/health` returned `version` `0.1.0`, an empty `git_sha` for this local image, and `environment` `development`. `/ready` returned HTTP 200 with `database`, `redis`, and `storage` true. One localhost `/ready` request measured `time_total` 0.054 seconds. Twenty `/health` requests issued by `curl.exe` on this Windows host took 1.261 seconds altogether, which includes starting curl. That is not a server-side latency budget.

`/ready` is HTTP 503 when Postgres, Redis, or the upload directory is unavailable.

## Database backups

Backups are `pg_dump` custom-format files on the `pgbackups` volume, which is not `pgdata`. Each file is mode `0600` and has a SHA-256 sidecar. Files older than `BACKUP_RETENTION_DAYS` (default 7) are deleted. The backup loop sleeps `BACKUP_INTERVAL_SECONDS` (default 86400) between dumps.

That interval is the recovery point objective target. It is not a guarantee. A failure between dumps can lose up to one interval of committed data. Redis is not in the dump.

The volume is on the same host as Postgres unless you mount `BACKUP_DIR` somewhere else. A same-host volume survives a container rebuild. It does not survive loss of that disk.

Start the scheduled job:

```text
docker compose --profile backup up -d backup
```

Verified restore into a second database, without replacing `sentinelops`:

```text
docker compose --profile backup run --rm --no-deps --entrypoint bash backup /ops/verify_restore.sh
```

Result on this workstation:

```text
BACKUP_OK
RESTORE_SECONDS=1.507
SOURCE_TABLES=41
RESTORE_TABLES=41
RESTORE_DATABASE=sentinelops_restore
```

1.507 seconds is one observation of dump plus restore plus the table-count check. It is not a recovery time guarantee. It does not include building a new host or repointing `DATABASE_URL`. The script refuses to restore over `PGDATABASE`.

To restore a chosen dump yourself, from a container that has `pg_restore` and the backup file:

```text
bash /ops/restore_postgres.sh /backups/<dump-file>.dump sentinelops_restore
```

Point the API at the restored database only after you have checked it. Do not run this against the live database name.

## Migrations

The API runs `alembic upgrade head` on startup. It retries while Postgres starts, then the process exits if the upgrade still fails. The worker does not migrate.

Historical revisions `0001` through `0005` are unchanged. `0002`'s downgrade does not undo the column changes from that revision. Do not use it as a rollback.

These downgrades were executed on a throwaway database by `pytest -m integration`:

- `0005` down to `0004`
- `0004` down to `0003`, which drops `confidence`, `rank`, and `details` on `root_cause_hypotheses`

A fresh database upgraded to `0005`. A database stamped at `0004` upgraded to `0005`.

## Uploads

Files are on the local filesystem. Compose bind-mounts `./backend/var/uploads` to `/data/uploads` for the API and the worker. A restart of those containers keeps the files because the directory is on the host. A container without that mount, or with an ephemeral filesystem, does not. This is not object storage.

Writes use a temporary file in the same directory and then rename it. If the database commit fails after a write, the new object is deleted. Extraction of the same attachment deletes the evidence rows it previously wrote before inserting them again. Download of a missing object returns 404. Delete removes the extraction job and that attachment's evidence, and only for the caller's organization. A disk delete error is returned to the client.

## Workers

The worker runs `arq app.worker.WorkerSettings`. `max_jobs` is 4. `max_tries` is 1. `job_timeout` is `RUN_TIMEOUT_SECONDS` (default 180).

New investigation jobs use id `run:{run_id}`. Attachment jobs use id `attachment:{id}`. A second enqueue of the same id is treated as already queued. `execute_run` returns without writing another report unless the run status is `queued`.

Statuses that already existed are unchanged: `queued`, `running`, `completed`, `failed`, `awaiting_input`, `awaiting_approval`, and the incident lifecycle strings. New string values are `partially_completed` and `cancelled`. There is no enum migration.

If a specialist task finishes with status `failed`, the run is `partially_completed`. A resolved incident is not left resolved in that case. If the worker is cancelled, or a `running` row is older than the job timeout when the API or worker starts, the run becomes `cancelled` with error `worker_interrupted`. It is not marked completed.

A failed or cancelled re-run does not delete older `agent_runs.report` values. When an older run has a report, the incident status is restored from that run. The incident payload sets `report_status` to `historical` and returns that earlier report when the latest run has an empty report.

Verified worker start after recreate:

```text
docker compose logs worker --tail 20
```

The log showed the worker starting for `run_investigation`, `resume_investigation`, and `process_attachment`.

## Tests that were run

Backend, inside Compose, with Postgres and Redis already up:

```text
docker compose run --rm --no-deps -e PYTHONPATH=/app api sh -c "ruff check app tests && mypy app && pytest -q --tb=line"
```

Ruff and mypy passed. Pytest: 104 passed in 43.24 seconds. That includes the migration tests and the upload failure, missing-file, cross-organization delete, and extraction-retry test.

Dependency scans on this workstation, with no package upgrades:

```text
docker compose run --rm --no-deps -e PYTHONPATH=/app api pip-audit
npx --yes pnpm@12.14.0 audit --audit-level=high
```

Both printed `No known vulnerabilities found`.

The API image built:

```text
docker build -t sentinelops-api:0.1.0 backend
```

The command exited 0 and tagged `sentinelops-api:0.1.0`. It was not pushed.

Frontend, from `frontend/` with the local toolchain:

```text
.\node_modules\.bin\tsc.cmd --noEmit
.\node_modules\.bin\eslint.cmd .
.\node_modules\.bin\vitest.cmd run
```

Typecheck and lint passed. Vitest: 37 passed. `next build` was run before the status-label change and succeeded. Typecheck was run again after that change.

## Release and rollback

`.github/workflows/ci.yml` runs Ruff, mypy, pytest, pip-audit, the Postgres migration and backup job, frontend typecheck, lint, Vitest, build, pnpm audit, a Docker image build, and Playwright. The e2e job copies `backend/.env.example` to `backend/.env` before Compose starts.

`.github/workflows/release.yml` is `workflow_dispatch` only. It records version `0.1.0` and the git SHA, builds `sentinelops-api:0.1.0`, and stops. It does not push the image and does not deploy.

To roll back an application image, run the previous git SHA or the previous image tag you built yourself. Schema rollback is only the downgrades listed above (`0005` to `0004`, then `0004` to `0003`). Do not downgrade `0002` and expect the schema to match that revision's upgrade in reverse.

`GIT_SHA` on `/health` is empty unless the image was built with `--build-arg GIT_SHA=<sha>`.

## Known operational limits

- The API image installs the dev extra and runs as root, because Compose runs pytest in that image.
- Redis has no password and no volume in Compose. A Redis restart drops the queue and rate-limit counters. Run state is in Postgres.
- Backups on `pgbackups` are same-host unless `BACKUP_DIR` is pointed at other storage.
- Uploads survive a restart only while `UPLOAD_DIR` is a persistent directory.
- There is no automatic production deployment.
