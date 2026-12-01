# Production gap analysis

Ranks use the tree as it existed at the start of the 9.0 work, before the changes in this milestone. Later documents record what was implemented and what was actually executed.

Severity is the damage if the gap is hit. Likelihood is how often a normal deployment would hit it. User, security, and recovery impact are high, medium, or low.

## 1. Backups live on the same host

- Severity: high. Likelihood: high. User impact: high. Security impact: low. Recovery impact: high.
- `pgbackups` and any `BACKUP_COPY_DIR` on this workstation are not an independent site. A disk loss removes Postgres and the copy together.
- Remediation: an S3-compatible destination, checksum verification, and a restore into a separate database. An off-host run still needs credentials that are not in this environment.

## 2. GitHub Actions has never been executed

- Severity: high. Likelihood: high. User impact: medium. Security impact: medium. Recovery impact: medium.
- `.github/workflows/ci.yml` and `.github/workflows/release.yml` exist. `gh` is not installed here. A green local pytest run is not a GitHub Actions run.
- Remediation: keep the workflow runnable, validate it locally, and record `github_actions_executed: false` until a real run exists.

## 3. Release images are not published

- Severity: high. Likelihood: high. User impact: medium. Security impact: medium. Recovery impact: high.
- The release workflow builds `sentinelops-api` and stops. There is no immutable tag in a registry and no rollback artifact.
- Remediation: a manual workflow that pushes `ghcr.io/<owner>/sentinelops-api` with the git SHA when `packages: write` is available. It must not deploy production.

## 4. No staging environment

- Severity: high. Likelihood: high. User impact: high. Security impact: medium. Recovery impact: medium.
- Frontend config points at Vercel-style settings. No Vercel project is linked from this machine. No backend host is defined.
- Remediation: document development, CI, staging, and production as separate credentials and data stores. Do not mark staging verified.

## 5. Uploads are local to one volume

- Severity: medium. Likelihood: high. User impact: high. Security impact: medium. Recovery impact: high.
- Losing the `uploads` volume loses evidence bytes even when Postgres rows remain. There is no copy to object storage.
- Remediation: a `local|s3` storage backend with the same key rules. Leave existing files where they are until an operator migrates them.

## 6. Metrics and worker traces are incomplete

- Severity: medium. Likelihood: high. User impact: medium. Security impact: low. Recovery impact: medium.
- JSON logs and optional FastAPI OpenTelemetry already exist. There is no metrics endpoint, no worker span, and no request id from the Next.js proxy.
- Remediation: one metrics endpoint with low-cardinality labels, a traceparent on ARQ jobs, and proxy propagation. Do not add a second collector stack.

## 7. Redis is a single queue

- Severity: medium. Likelihood: medium. User impact: medium. Security impact: low. Recovery impact: medium.
- One Redis process holds the queue. A crash drops in-flight jobs until Postgres recovery re-enqueues them. Rate-limit windows reset.
- Remediation: document the recovery command and test Redis restart. A second Redis is an operator choice, not a new cluster in this repository.

## 8. Single Postgres instance

- Severity: high. Likelihood: medium. User impact: high. Security impact: medium. Recovery impact: high.
- Compose runs one database. There is no replica and no automatic failover.
- Remediation: document restore. Do not add a replica manager without a host to run it.

## 9. Claim support is a deterministic overlap check

- Severity: medium. Likelihood: high. User impact: medium. Security impact: low. Recovery impact: low.
- Citation id validity and claim support are separate. The support check can pass a sentence that shares tokens with evidence and still miss a meaning change.
- Remediation: keep the check authoritative for computable facts. A live model run, when a key exists, is a separate record. Do not replace the engine.

## 10. Runtime image still starts as root for the entrypoint

- Severity: low. Likelihood: medium. User impact: low. Security impact: medium. Recovery impact: low.
- The server process is uid 10001. The entrypoint is root so it can `chown` `/data/uploads`. A read-only root filesystem would break that and Alembic's need to read the app tree.
- Remediation: `no-new-privileges` and a memory limit. Leave the upload directory writable.

## 11. CI Redis health check is unproven

- Severity: medium. Likelihood: medium. User impact: low. Security impact: low. Recovery impact: low.
- The workflow uses Bitnami Redis and `redis-cli -a`. That health command can fail on a warning to stderr. The job has never run.
- Remediation: add `--no-auth-warning` and keep the password. Do not publish Postgres.

## 12. Diagnostics can leak configuration if added carelessly

- Severity: medium. Likelihood: low. User impact: low. Security impact: high. Recovery impact: low.
- `/ready` already returns dependency booleans. A future diagnostics route must not echo DSNs, keys, or cookies.
- Remediation: an authenticated diagnostics document with an explicit allow-list of fields.
