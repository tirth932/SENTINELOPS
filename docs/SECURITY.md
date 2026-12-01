# Security

## Sessions

Passwords are hashed with Argon2. Session tokens are opaque random values. Only the SHA-256 hash is stored. The cookie `so_session` is HttpOnly, SameSite=Lax, and `Secure` when `COOKIE_SECURE=true`. CSRF uses a non-HttpOnly `so_csrf` cookie and the `X-CSRF-Token` header on mutating requests.

Auth routes are rate limited in Redis per client address.

## Tenant scope

Queries filter on the membership `org_id`. A session cannot read another organization's incidents, attachment downloads, attachment deletes, reports, follow-ups, evidence rows, or investigation runs. A cross-organization response is 404 and the body does not include the other organization's title, filename, or report text. Rate-limit keys include the organization id (`rl:…:{org_id}`). Background extraction writes evidence only for the attachment's organization.

Redis in Compose requires `REDIS_PASSWORD`. The password is in `REDIS_URL` for the API and worker. It is a Compose default, not a production secret.

## Secrets

`GROQ_API_KEY`, Langfuse keys, and `SECRET_KEY` come from the environment. They are not written into the frontend bundle. Settings reports only whether a key is configured. The memory writer scrubs common secret patterns before insert.

Do not commit `backend/.env` or `frontend/.env.local`.

## Tool sandbox

The registry validates arguments with Pydantic, enforces role, timeout, retries, a call budget, dry-run, and idempotency, and writes `agent_tool_calls` plus `audit_logs`. There is no shell tool and no free-form SQL tool. Remediation changes simulator state only.

## Prompt injection

Logs are marked untrusted. The analyzer drops lines that look like instructions. Scenario `prompt_injection` expects the graph not to follow them.

## Headers

Next.js sends `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, and a locked-down `Permissions-Policy`.

## Production notes

`APP_ENV=production` refuses to boot with the development `SECRET_KEY`, `COOKIE_SECURE=false`, `SEED_DEMO=true`, the Compose database password, or Groq selected without `GROQ_API_KEY`. Development still ignores an empty Groq key and uses the deterministic narrator.

Structured logs redact password, token, secret, API key, authorization, and database URL fields. They do not redact token counts. `GET /api/v1/diagnostics` is an allow-list and requires a session. `GET /api/v1/metrics` has no organization, user, incident, or request labels.

## Rotation

Rotate one secret at a time. Restart the API and the worker after the environment changes. Do not commit the new value.

- `SECRET_KEY`: generate at least 32 random characters and restart. Session rows stay valid. The cookie is an opaque token whose SHA-256 is stored in Postgres, so a new `SECRET_KEY` does not by itself log people out. Production still refuses to boot with a short or default value.
- Postgres: create a new password, update `DATABASE_URL` on the API, worker, and MCP, and restart them. Confirm `/ready` before deleting the old password.
- Redis: change `requirepass`, update `REDIS_URL`, and restart Redis, the API, and the worker. Expect the queue to be empty after a restart that cannot authenticate to the old data. Startup recovery requeues unfinished runs from Postgres.
- `GROQ_API_KEY`: replace the environment value and restart the API and worker. A wrong key fails narration and leaves the deterministic report.
- Object storage keys: replace `STORAGE_S3_*` or `BACKUP_S3_*` and restart. The previous backup objects remain readable until you delete that key's access.

## Uploads and recommendations

Attachment download and delete are limited to the caller's organization. A missing file is a 404. Log lines that match the prompt-injection pattern are excluded from causal evidence and are not tool instructions. Recommendations from the evidence engine stay `executable: false`. Object keys are prefixed with the organization id, and a key containing `..` is rejected.

A scan of tracked files found no committed `.env` and no live cloud or Groq keys. The strings `AKIA` and `gsk_` appear only as alternatives inside the scrub expression in `backend/app/agents/report.py`. Container processes use `no-new-privileges` and a memory limit. The entrypoint is still root long enough to prepare `/data/uploads`, then the server runs as uid 10001. The root filesystem is not read-only, because that entrypoint and Alembic need a writable upload directory.
