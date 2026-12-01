# Disaster recovery

The primary database is Postgres. Uploads default to the local `uploads` volume. Redis holds the queue and rate-limit windows. A backup on the same disk as `pgdata` is not an independent copy.

## What each store holds

| Store | Loss means | Rebuild |
| --- | --- | --- |
| Postgres | Incidents, reports, sessions, checkpoints | Restore a dump into a new database, then point `DATABASE_URL` at it |
| Uploads | Evidence bytes. Rows in Postgres remain | Restore the object or ask the operator to upload the file again |
| Redis | In-flight ARQ jobs and rate-limit windows | Start Redis. API or worker startup runs `recover_stuck_runs` for rows still queued or running |

Queued work can be reconstructed from `agent_runs.status` in Postgres. The ARQ payload itself cannot. `max_tries` is 1, so recovery enqueues `run:{id}:resume` when the original job id is still present.

## Recovery point and recovery time

These are measured on this workstation, not targets.

The 8.2 same-host copy of a custom-format dump took about 2 seconds and the restore into `sentinelops_restore` took about 3 seconds. That dump's sha256 was `085a1ff10ec88d4c71e49f214169d64d674835e08cfa7c39513baac4c8d403bc`. The 9.0 same-host copy took 3 seconds and the restore took 5 seconds. The sha256 was `fc01e34d39393fd08e97f00beea7761739dac99c303282dd2978172288ff3c38`. Public tables were 41 and 41. Agent runs were 191 and 191. The source database was left in place. An S3 round trip against a real bucket was not run: the MinIO image could not be pulled. The in-process S3 test did pass. Both copies are same-host.

Until an operator schedules `ops/backup_loop.sh` or an external cron, the recovery point is the last successful dump. With the default daily loop, unscheduled work since that dump is gone.

## Same-host dump

From a shell that can reach Postgres. Do not point `BACKUP_DIR` at the Postgres data directory.

```bash
export PGHOST=postgres PGUSER=sentinel PGDATABASE=sentinelops
export PGPASSWORD="$PGPASSWORD"
export BACKUP_DIR=/backups
bash ops/backup_postgres.sh
bash ops/restore_postgres.sh /backups/sentinelops_<stamp>.dump sentinelops_restore
```

`restore_postgres.sh` refuses a target equal to `PGDATABASE`. It checks the sha256 sidecar before `pg_restore`.

## S3-compatible copy

Leave `BACKUP_S3_BUCKET` empty to keep the directory copy only. When it is set, the API image uploads after the checksum file exists:

```bash
export BACKUP_S3_ENDPOINT=https://s3.example
export BACKUP_S3_BUCKET=sentinelops-backups
export BACKUP_S3_ACCESS_KEY_ID=...
export BACKUP_S3_SECRET_ACCESS_KEY=...
export BACKUP_S3_REGION=us-east-1
python -m app.backup upload /backups/sentinelops_<stamp>.dump --revision "$(alembic -c backend/alembic.ini current)"
```

The object key is `postgres/<filename>`. A `.partial` object is not a valid backup. The checksum object and `metadata.json` are written after the dump checksum matches. Retention deletes older dumps only after that check, and it does not delete the object that just succeeded or the last remaining dump.

Download and verify, still without touching the primary database:

```bash
export PGDATABASE=sentinelops
python -m app.backup restore --key postgres/sentinelops_<stamp>.dump --dest /tmp/sentinelops.dump --target sentinelops_restore
bash ops/restore_postgres.sh /tmp/sentinelops.dump sentinelops_restore
```

`APP_ENV=production` rejects an `http://` backup endpoint.

The Compose profile `backup-s3` starts MinIO on `127.0.0.1:9010` with the development user `sentinelops`. Port 9000 is left alone because other local projects may already use it. That process is on the same machine. It proves the client. It is not an independent site.

```bash
docker compose --profile backup-s3 up -d minio
```

## Restore report

After `pg_restore`, compare the separate database with the source. Do not drop `sentinelops` as part of the check.

```bash
psql -d sentinelops_restore -c "SELECT version_num FROM alembic_version;"
psql -d sentinelops_restore -c "SELECT count(*) FROM organizations;"
psql -d sentinelops_restore -c "SELECT count(*) FROM incidents;"
psql -d sentinelops_restore -c "SELECT count(*) FROM agent_runs;"
```

Switch traffic only by changing `DATABASE_URL` to a database you have already restored and checked. An image rollback does not undo a migration that already committed.

## Drills

| Drill | What to do | Expected |
| --- | --- | --- |
| Database loss | Restore into `sentinelops_restore`. Point a new API at that URL only after the counts match | Primary name is never the restore target |
| Redis loss | `docker compose restart redis`, then restart the API or worker | `recover_stuck_runs` requeues unfinished runs. Rate-limit windows start over |
| Worker interrupt | `bash ops/test_worker_sigterm.sh` with the hold env set | Run is interrupted and can resume from the checkpoint |
| API restart | `docker compose restart api` | `/health` returns, `/ready` checks Postgres, Redis, and storage |
| Missing upload | Delete one object key | Extraction sets the attachment to `failed`. Other incidents stay |
| Corrupt backup | Change one byte or the sidecar | `sha256sum --check` or `download_verified` fails and does not replace a good file |
| Storage endpoint down | Stop MinIO or block the endpoint | `/ready` is 503 when `STORAGE_BACKEND=s3`. The local backend still uses the disk |

## Uploads

`STORAGE_BACKEND=local` is the default. `STORAGE_BACKEND=s3` uses the same key rules, including the organization prefix and the rejection of `..`. Files already on disk stay there. Copy them with a separate job if you change backends. Do not point production at the MinIO development password.
