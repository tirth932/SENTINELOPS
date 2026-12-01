# SentinelOps 8.2 validation

Results directory: `backend/scenarios/results/20261201T054627Z`.
The 8.1 directory `backend/scenarios/results/20261130T124923Z` was not modified.
This milestone is a validation closure. It does not make the project production-ready.

## 1. Executive summary

Clock skew, upload rejection, WebKit sign-in, and the investigations-list locator now pass on executed checks. The live HTTP suite is 23/23. The transform suite is 15/15, including skew, with the redis-outage category unchanged. Citation id validity is 79/79 and claim support is 79/79, with 0 unsupported material claims on those runs. Chromium, Firefox, and WebKit each passed 10 Playwright tests. Unit pytest is 134 passed. Integration pytest on the Compose network is 14 passed and 0 skipped. GitHub Actions was not executed because `gh` is not installed.

## 2. Root cause of each 8.1 gap

- Clock skew: `clock_skew` shifted one timestamp and tagged only that line. Disclosure requires two rows that share a `request_id` or `trace_id` and a gap above 5 seconds, so the fixture never disclosed skew.
- Uploads: the New investigation form created the incident first and uploaded afterward. An MP4 could be rejected and still leave an investigation. Extension and browser MIME were not enough to reject video or executable bytes.
- WebKit sign-in: the retained trace contains no `POST /api/v1/auth/login`. `locator.fill` left the controlled `type=email` field empty in WebKit, the form failed constraint validation, and submit never ran. A typed email produced HTTP 200 and two `Set-Cookie` headers, `so_session` and `so_csrf`.
- Investigations list: `getByRole('heading', { name: 'Investigations' })` also matched Command Center headings, and the nav badge was part of the link's accessible name. The page search field shares the name Search with a header button.
- Host pytest: tenant, live Redis, and two-process tests talked to host `postgres`, `/tmp`, and `cwd=/app`. `LocalStorage` treated `/etc/passwd` as a relative path on Windows. Redis cleanup in `finally` replaced a skip with a timeout failure.

## 3. Code changes

- `backend/scenarios/transforms.py`: the shifted line and the next distinct timestamped line in that file share `request_id=skew-1`. Other timestamps stay put.
- `backend/app/evidence/relate.py`: a row that already has `duplicate_of` is excluded from the skew group. The two-row, 5-second rule is unchanged. Unzoned stamps stay `timezone_known: false`.
- `backend/app/files/validate.py`: bytes are sniffed. Accepted content is UTF-8 text (`.txt`, `.md`, `.log`, `.csv`, `.json`, `.yaml`, `.yml`), JPEG, PNG, WEBP, PDF, and DOCX. MP4 (`ftyp`), `MZ`, and ELF are rejected regardless of extension or browser MIME. Reads stop at 10 MB plus one byte. A declared `Content-Length` above 10 MB is rejected before the body is kept.
- `POST /api/v1/uploads/check` sniffs and stores nothing. The form checks every selected file before `POST /incidents`. A later store failure deletes that new incident only when it has no agent run.
- `frontend/src/app/api/v1/[...path]/route.ts` appends each `Set-Cookie` value separately. `HttpOnly`, `SameSite=lax`, and CSRF flags are unchanged. `COOKIE_SECURE` stays false on local HTTP.
- The investigations nav badge is `aria-hidden`. The list exposes `Loading investigations`, `Investigation list`, and `Could not load incidents`.
- `LocalStorage._path` raises `ValueError` for an empty key, a leading slash, an absolute path, or a path that escapes the root.
- Tenant, live Redis, and two-process rate-limit tests are marked `integration`. Process tests use a temporary log directory and the backend working directory. Redis test cleanup cannot replace the test result.
- The dev image restores the uvicorn command. `ENTRYPOINT []` had cleared the runtime `CMD`, so Compose reported `no command specified`.
- `.github/workflows/ci.yml`: the backend job uses `-m "not integration and not live"`. The migrations job runs `-m integration` with Redis password `sentinelops-dev` and `LLM_PROVIDER=deterministic`. The e2e job sets the same provider and password. `backend/.env.example` `REDIS_URL` uses that password.

## 4. Clock skew

Command: `python -m scenarios --api http://localhost:8000 --timeout 180 --transforms --out backend/scenarios/results/20261201T054627Z`

Exit code: 0.

Counts: transforms 15 passed, 0 failed. The `skew` row outcome is `pass`. `clock_skew` is present in both `conflicts` and `timestamp_notes`. Leading category remains `redis_connection_failure`. Decision remains `supported`.

Unit coverage in `backend/tests/test_clock_skew.py` is inside the 134 passing unit tests: two shared ids disclose skew, one tagged row does not, two rows without a shared id do not, an unzoned stamp stays unknown, exact duplicates do not disclose skew, and the category stays `redis_connection_failure`.

## 5. Uploads

`upload_validation_results.json` timings, exit code 0:

| Check | Result | Seconds |
| --- | --- | --- |
| Small log | accepted | 0.000073 |
| MP4 signature | rejected | 0.000024 |
| File at the 10 MB boundary | accepted | 0.004486 |
| One byte over 10 MB | rejected | 0.00536 |

Playwright `natural language intake rejects an empty form and a bad file type` passed on all four projects. `clip.mp4` stays on New investigation, the rejection text is shown, and Remove clears the file.

Integration `test_rejected_http_upload_leaves_no_attachment_or_job` passed inside the 14 integration tests. It is no longer skipped.

## 6. Browser results

Command from `frontend`, with `PLAYWRIGHT_BROWSERS_PATH` set to the installed cache `4fb536a72dcd4236e6cf2dd0d26cd6f7`:

`pnpm exec playwright test --project=chromium-desktop --project=chromium-mobile --project=firefox-desktop --project=webkit-desktop`

Exit code: 0. 40 passed, 0 failed, 0 skipped. Duration 180959 ms.

| Project | Passed |
| --- | --- |
| chromium-desktop | 10 |
| chromium-mobile | 10 |
| firefox-desktop | 10 |
| webkit-desktop | 10 |

WebKit sign-in reaches Command Center. Invalid credentials stay on `/login`. Reload keeps the session. Log out lands on `/`, and `/dashboard` then redirects to `/login`. The investigations test uses the Primary nav link `Investigations` with `exact: true`, the search textbox, the seeded row and status New, the empty search state, the loading status, and the `Could not load incidents` alert.

## 7. Unit and integration pytest

Unit, working directory `backend`:

`python -m ruff check app tests scenarios` exit 0, all checks passed.
`python -m mypy app` exit 0, 65 source files.
`python -m pytest -q --tb=line -m "not integration and not live"` exit 0, 134 passed, 14 deselected, 18.99s.

Integration, Compose network, Postgres not published:

`docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --no-deps -e DATABASE_URL=postgresql+asyncpg://sentinel:sentinel@postgres:5432/sentinelops -e REDIS_URL=redis://:sentinelops-dev@redis:6379/0 -e LLM_PROVIDER=deterministic api pytest -q --tb=line -rs -m integration`

Exit code 0. 14 passed, 0 skipped, 134 deselected, 43.77s.

The tenant test waits until the uploaded log is `ready` before it starts the investigation. A real incident with no extracted file and no live model finishes as `awaiting_configuration`, which is why an earlier run of this test stopped there.

## 8. GitHub Actions

GitHub Actions was not executed. `gh` is not installed, so the `ci` workflow was not dispatched. There is no run URL. Local equivalents and their exit codes are in `ci_results.json`.

## 9. Scenario, citation, and recovery regression

Scenario command is the same command as section 4. Exit code 0.

- HTTP scenarios: 23 passed, 0 failed.
- Citation id validity on those runs: 79/79.
- Claim support on those runs: 79/79. Method is distinctive-token overlap, a verbatim span, a recomputed number, or causal-edge membership.
- Unsupported material claims on those runs: 0.
- Recommendation checks require `executable: false`.
- Adversarial `citation_validation.json`: citation ids 8/8 valid, claim support 0/8, unsupported material claims 8, expected failures 8.

Checkpoint command: `bash ops/test_checkpoint_resume.sh` via Git Bash. Exit code 0.

- Run `e8830102-77cc-43ce-a5cf-da1963a06bcf`.
- Checkpoint pending while running: true.
- Open idle transactions: 0.
- Resumed once: true.
- Final status: `needs_evidence`.
- Agent runs: 1. Reports: 1. Duplicated specialist tasks: 0.
- Outcome: pass.

Tenant isolation is the integration test in section 7, included in the 14 passed tests.

## 10. Performance and runtime image

Upload timings are in section 5. Rejection of an MP4 signature is faster than accepting a small log. A file at the 10 MB boundary was accepted in 0.004486 seconds.

Runtime image `sentinelops-runtime:82`, built with `docker build -f backend/Dockerfile --target runtime`. The entrypoint drops to uid 10001 (`docker run --rm sentinelops-runtime:82 python -c "import os; print(os.getuid())"`, exit 0, output `10001`). Inside that container, `/api/v1/health` returned `status=ok` and `/api/v1/ready` returned `status=ready` with database, redis, and storage true.

Frontend, one command, exit 0: `pnpm exec tsc --noEmit`, `pnpm exec eslint .`, `pnpm test` (37 passed), `pnpm build` (Next.js 16.4.6 compiled).

Backup command: `bash ops/test_backup_copy.sh`. Exit code 0. Outcome pass. Copy 2 seconds, restore 3 seconds. Public tables 41/41. Agent runs 147/147. Source database `sentinelops` left in place. Restore database `sentinelops_restore`. Copy sha256 `085a1ff10ec88d4c71e49f214169d64d674835e08cfa7c39513baac4c8d403bc`.

The backup copy is another directory on this host. `separate_disk` is false. `remote_storage` is false.

## 11. Remaining limitations

- GitHub Actions has no run. The workflow file is updated and the same commands passed locally.
- The backup copy is another directory on this host. It is not a separate disk and it is not remote storage.
- WebKit sign-in depends on typing into the email field. Programmatic `fill` on the controlled email input does not stick in this WebKit build.
- A real investigation with no extracted file and no live model stops at `awaiting_configuration`.
- Claim support is token overlap, a verbatim span, arithmetic, or stored-edge membership. It is not semantic entailment.

## 12. Readiness

A line is complete only with a command, an exit code, and a count.

| Category | Evidence |
| --- | --- |
| Local development | Dev Compose up, API `/health` and `/ready` ok. Worker `LLM_PROVIDER=deterministic`, both holds 0 at start. Frontend `pnpm build` exit 0. |
| Deterministic investigation correctness | `python -m scenarios --api http://localhost:8000 --timeout 180 --transforms` exit 0. 23/23 scenarios, 15/15 transforms. |
| Evidence trust | Same command. Citation ids 79/79, claim support 79/79, unsupported claims 0. Adversarial file: ids 8/8, support 0/8. |
| Upload security | Playwright 4/4 projects passed the mp4 intake test. Integration upload test passed inside 14/14. Timing command exit 0. |
| Browser compatibility | Playwright four projects, exit 0, 40 passed. |
| Worker recovery | `bash ops/test_checkpoint_resume.sh` exit 0. Resumed 1, idle transactions 0, final `needs_evidence`, 1 run, 1 report, 0 duplicated tasks. |
| Tenant isolation | Integration pytest exit 0, 14 passed, including `test_two_organizations_cannot_read_each_other`. Postgres was not published. |
| Backup and disaster recovery | `bash ops/test_backup_copy.sh` exit 0. Tables 41/41, agent runs 147/147. Same-host directory only. |
| CI/release confidence | GitHub Actions was not executed. Local unit exit 0 (134 passed), integration exit 0 (14 passed), frontend build exit 0, Playwright exit 0 (40 passed). Runtime image uid 10001. |

## 13. Reproduce

From the repository root, with the dev stack already up and `LLM_PROVIDER=deterministic`:

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build api worker postgres redis
```

```
backend\.venv\Scripts\python.exe -m ruff check app tests scenarios
backend\.venv\Scripts\python.exe -m mypy app
backend\.venv\Scripts\python.exe -m pytest -q --tb=line -m "not integration and not live"
```

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --no-deps -e DATABASE_URL=postgresql+asyncpg://sentinel:sentinel@postgres:5432/sentinelops -e REDIS_URL=redis://:sentinelops-dev@redis:6379/0 -e LLM_PROVIDER=deterministic api pytest -q --tb=line -rs -m integration
```

```
backend\.venv\Scripts\python.exe -m scenarios --api http://localhost:8000 --timeout 180 --transforms --out backend/scenarios/results/20261201T054627Z
```

```
$env:PLAYWRIGHT_BROWSERS_PATH = "C:\Users\Nichetech\AppData\Local\Temp\cursor-sandbox-cache\4fb536a72dcd4236e6cf2dd0d26cd6f7\playwright"
pnpm exec playwright test --project=chromium-desktop --project=chromium-mobile --project=firefox-desktop --project=webkit-desktop
```

```
"C:\Program Files\Git\bin\bash.exe" ops/test_checkpoint_resume.sh
"C:\Program Files\Git\bin\bash.exe" ops/test_backup_copy.sh
```
