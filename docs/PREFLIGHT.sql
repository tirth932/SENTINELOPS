-- Read-only checks before a future unique index. Do not run the index statements
-- at the bottom until every check above them returns zero rows.
-- This file does not change data.

-- More than one open investigation for one incident.
SELECT incident_id, count(*) AS open_runs
FROM agent_runs
WHERE status IN ('queued', 'running', 'awaiting_input', 'awaiting_approval')
GROUP BY incident_id
HAVING count(*) > 1;

-- Two upload rows (run_id IS NULL) with the same evidence key.
SELECT incident_id, evidence_key, count(*) AS copies
FROM evidence_records
WHERE run_id IS NULL
GROUP BY incident_id, evidence_key
HAVING count(*) > 1;

-- Run rows whose incident is missing.
SELECT r.id
FROM agent_runs r
LEFT JOIN incidents i ON i.id = r.incident_id
WHERE i.id IS NULL;

-- Evidence rows whose incident is missing.
SELECT e.id
FROM evidence_records e
LEFT JOIN incidents i ON i.id = e.incident_id
WHERE i.id IS NULL;

-- Attachments still processing or uploaded.
SELECT id, incident_id, status, lease_until
FROM attachments
WHERE status IN ('uploaded', 'processing');

-- Runs the continuation endpoint can claim.
SELECT id, incident_id, status, lease_until
FROM agent_runs
WHERE status IN ('queued', 'running', 'awaiting_input', 'awaiting_approval');

-- Session advisory locks. objsubid 1 is the attachment bigint namespace.
-- objsubid 2 is the run and migration pair.
SELECT locktype, classid, objid, objsubid, granted
FROM pg_locks
WHERE locktype = 'advisory';

-- Checkpoint tables, when the saver has created them.
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name LIKE 'checkpoint%';

-- Apply these only after the checks above return no blocking rows.
-- They are not part of revision 0007.
--
-- CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_one_open_run
--   ON agent_runs (incident_id)
--   WHERE status IN ('queued', 'running', 'awaiting_input', 'awaiting_approval');
--
-- CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_upload_evidence_key
--   ON evidence_records (incident_id, evidence_key)
--   WHERE run_id IS NULL;
--
-- Do not create a unique index on (incident_id, evidence_key) without the
-- run_id filter. Upload rows and run rows share keys on purpose.
