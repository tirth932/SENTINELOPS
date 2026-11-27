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

Change `SECRET_KEY`. Set `COOKIE_SECURE=true` behind HTTPS. Set `APP_ENV=production` so `SEED_DEMO` is ignored. Bind the MCP server to localhost. The Compose database password is a development default.
