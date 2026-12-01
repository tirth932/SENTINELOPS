# Incident response

SentinelOps recommendations inside an investigation stay `executable: false`. The commands below are for the operator of SentinelOps itself.

An application image rollback does not reverse an Alembic revision that already ran. If the new schema is incompatible with the previous image, restore the database from the last dump taken before the migration, or ship a forward migration. Do not run `alembic downgrade` unless that revision's downgrade was tested. `0002` is not a full reverse.

## 1. API unavailable

- Symptoms: `/api/v1/health` does not answer. The browser shows proxy errors.
- Diagnose: `docker compose ps api` and `docker compose logs api --tail 100`.
- Causes: process crash, failed migration, port conflict.
- Remediation: fix the logged exception. If the migration failed, leave the previous API running and do not send traffic to the new process.
- Verify: `curl -fsS http://127.0.0.1:8000/api/v1/health`.
- Escalation: if the database was migrated and the process still exits, follow "Failed migration".

## 2. Database unavailable

- Symptoms: `/api/v1/ready` is 503 and `database` is false. Logs say `migration_failed` or a connection error.
- Diagnose: `docker compose ps postgres` and `docker compose exec postgres pg_isready -U sentinel -d sentinelops`.
- Causes: Postgres down, disk full, wrong `DATABASE_URL`.
- Remediation: start Postgres. Do not create a second data directory over `pgdata`.
- Verify: `/ready` shows `database: true`.
- Escalation: if the data directory is gone, restore. See `docs/DISASTER_RECOVERY.md`.

## 3. Redis unavailable

- Symptoms: `/ready` shows `redis: false`. New investigations return unavailable. Rate limits fall back to the API process.
- Diagnose: `docker compose exec redis redis-cli -a "$REDIS_PASSWORD" ping`.
- Causes: Redis down, wrong password, full disk on `redisdata`.
- Remediation: `docker compose restart redis`, then restart the API and worker so recovery runs.
- Verify: `/ready` shows `redis: true`. Unfinished runs are queued again.
- Escalation: if the volume is corrupt, start with an empty volume. Postgres remains the record of investigations. Queue contents are gone.

## 4. Queue backlog

- Symptoms: `sentinelops_queue_depth` stays high. Runs remain `queued`.
- Diagnose: `curl -fsS http://127.0.0.1:8000/api/v1/metrics | findstr queue`.
- Causes: worker down, `max_jobs` saturated, investigations hitting `RUN_TIMEOUT_SECONDS`.
- Remediation: restart the worker. Do not raise `max_tries`. One worker process is the Compose layout.
- Verify: queue depth falls and runs leave `queued`.
- Escalation: if jobs fail in a loop, read the worker log before enqueueing more work.

## 5. Worker crash

- Symptoms: no heartbeat (`sentinelops_worker_up` 0). Runs stay `running`.
- Diagnose: `docker compose logs worker --tail 100`.
- Causes: OOM (the Compose limit is 1g), unhandled exception, host restart.
- Remediation: `docker compose up -d worker`. Startup calls `recover_stuck_runs`.
- Verify: heartbeat returns and the interrupted run reaches a terminal status or resumes.
- Escalation: a second interrupt cancels the run instead of resuming it again.

## 6. Checkpoint recovery failure

- Symptoms: log event `recovery_checkpoint_unavailable` or `recovery_enqueue_failed`.
- Diagnose: confirm Postgres accepts connections and the checkpoint tables exist.
- Causes: database down during worker startup, or the original job id still blocking enqueue.
- Remediation: restore Postgres connectivity and restart the worker. Recovery uses `run:{id}:resume` when `run:{id}` is still in Redis.
- Verify: the run status changes from `running`.
- Escalation: if the checkpoint is unreadable, cancel that run in the product and start a new investigation. Do not delete other organizations' rows.

## 7. Upload storage unavailable

- Symptoms: `/ready` shows `storage: false`. New uploads fail.
- Diagnose: local mode, check that `UPLOAD_DIR` exists and is writable. S3 mode, check the endpoint from the API network.
- Causes: missing volume, full disk, object store down, wrong keys.
- Remediation: restore the volume or the endpoint. Do not switch `STORAGE_BACKEND` until existing keys are copied.
- Verify: `/ready` shows `storage: true` and a small text upload reaches `ready`.
- Escalation: a missing object fails that attachment only.

## 8. LLM provider outage

- Symptoms: log event `llm_call` with `outcome=error`. The report narrative is empty.
- Diagnose: confirm `LLM_PROVIDER`, the timeout, and that the key is present without printing it.
- Causes: timeout, HTTP 429, invalid key, malformed JSON.
- Remediation: leave the deterministic findings in place. A provider failure must not be marked as a successful narrative. Set `LLM_PROVIDER=deterministic` if narration is blocking operations.
- Verify: a new investigation still stores evidence and a report.
- Escalation: rotate `GROQ_API_KEY` if the provider rejected the credential.

## 9. High memory

- Symptoms: the API or worker container is killed. Compose memory limit is 1g for each.
- Diagnose: `docker stats`. `sentinelops_process_rss_bytes` is present inside Linux.
- Causes: a large extraction, too many concurrent jobs (`max_jobs` is 4), a leak.
- Remediation: restart the worker. Leave `max_jobs` at 4 unless you have measured headroom.
- Verify: the process stays up through one investigation.
- Escalation: if a single file approaches 10 MB and memory still spikes, keep the upload cap.

## 10. Disk exhaustion

- Symptoms: Postgres errors, backup failures, upload `.partial` files left behind.
- Diagnose: `docker system df` and the host disk.
- Causes: `pgdata`, `uploads`, `pgbackups`, or container logs.
- Remediation: free space that is not the only backup. Do not delete the newest dump to make room for a failing dump.
- Verify: a new backup completes and `/ready` is 200.
- Escalation: move backups to `BACKUP_S3_BUCKET` on another service.

## 11. Database connection exhaustion

- Symptoms: requests wait or fail. `sentinelops_db_pool_checked_out` is close to `sentinelops_db_pool_size`.
- Diagnose: `SELECT count(*) FROM pg_stat_activity WHERE datname = 'sentinelops';`
- Causes: pool held by slow requests, too many API processes, idle transactions.
- Remediation: restart the API after the slow requests finish. Do not raise the pool until the idle sessions are explained.
- Verify: checked-out connections drop and `/ready` is 200.
- Escalation: look for a lock on an incident row during extraction.

## 12. Failed deployment

- Symptoms: the new process never becomes ready. The workflow or the operator reports a failed health check.
- Diagnose: read the new process logs. Compare `git_sha` on `/health` with the tag you intended.
- Causes: bad environment, migration error, image pull failure.
- Remediation: keep the previous image serving. Do not point traffic at the new container.
- Verify: the previous `/health` still returns its previous `git_sha`.
- Escalation: if the migration ran, use "Failed migration". The image can go back. The schema might not.

## 13. Failed migration

- Symptoms: API log `migration_failed`. The new process exits.
- Diagnose: the exception type in the log. `alembic current` against the database.
- Causes: SQL error, database unreachable, a revision that assumes data that is not there.
- Remediation: fix forward, or restore the dump taken before the migration into a new database and point `DATABASE_URL` at that database. Do not assume `downgrade` is safe.
- Verify: `alembic current` matches the revision the running image expects, and `/ready` is 200.
- Escalation: stop the rollout. The previous image may not understand the new schema.

## 14. Backup failure

- Symptoms: `backup_postgres.sh` or `python -m app.backup upload` exits non-zero.
- Diagnose: the command output. Confirm the checksum sidecar. Look for a `.partial` object and ignore it.
- Causes: Postgres down, disk full, object store rejected the upload, checksum mismatch.
- Remediation: leave the previous dump. Fix the cause and run the backup again.
- Verify: the new object has a matching `.sha256`, and the previous object is still there.
- Escalation: if two scheduled backups fail, treat the last good dump as the recovery point and page the operator.

## 15. Restore

- Symptoms: you are about to recover data, or a restore check failed.
- Diagnose: checksum, target name, and free disk.
- Causes: a request to load the dump onto the primary, a bad checksum, a revision the application cannot read.
- Remediation: restore only into `sentinelops_restore` or another name that is not `PGDATABASE`. Compare table counts, organizations, incidents, and agent runs.
- Verify: the report matches the source counts and `SELECT 1` works on the new database.
- Escalation: do not cut traffic over until the revision in `alembic_version` is one the image can boot.
