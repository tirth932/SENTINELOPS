# Security

## Sessions

Passwords are hashed with Argon2. Session tokens are opaque random values. Only the SHA-256 hash is stored. The cookie `so_session` is HttpOnly, SameSite=Lax, and `Secure` when `COOKIE_SECURE=true`. CSRF uses a non-HttpOnly `so_csrf` cookie and the `X-CSRF-Token` header on mutating requests.

Auth routes are rate limited in Redis per client address.

## Tenant scope

Queries filter on the membership `org_id`. A session cannot read another organization's incidents, memories, or evaluations.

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

Structured logs redact password, token, secret, API key, authorization, and database URL fields. They do not redact token counts.

Attachment download and delete are limited to the caller's organization. A missing file is a 404. Log lines that match the prompt-injection pattern are excluded from causal evidence and are not tool instructions. Recommendations from the evidence engine stay `executable: false`.

A scan of tracked files found no committed `.env` and no live cloud or Groq keys. The strings `AKIA` and `gsk_` appear only as alternatives inside the scrub expression in `backend/app/agents/report.py`.
