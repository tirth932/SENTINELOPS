# Regression report

Recorded from the local workspace on 24 Nov 2026. Commands were not retried to turn a failure into a pass. A repeat that failed because the service-map page was edited while the browser was running is listed separately and was followed by a clean run of that flow.

## Backend

```text
docker compose run --rm --no-deps -e PYTHONPATH=/app api sh -c "ruff check app tests && pytest -q --tb=line && pytest -q --tb=line && pytest -q --tb=line"
```

- ruff: all checks passed
- pytest: 29 passed, then 29 passed, then 29 passed

```text
docker compose run --rm --no-deps -e PYTHONPATH=/app api mypy app
```

- mypy: success, 49 source files

## Live stack

Compose came up. `GET /api/v1/health` returned 200. The seeded account `demo@sentinelops.dev` logged in. `INC-1042` was queued on the worker, paused for approval, approved, and finished `resolved` with recovery verification passed. The MCP process listened on port 8001.

## Frontend

- `pnpm exec tsc --noEmit`: passed
- `pnpm exec vitest run`: 2 passed
- `pnpm lint`: passed
- `pnpm build`: passed (12 routes)
- `pnpm audit --audit-level=high`: no known vulnerabilities

Playwright against `next start` (`--repeat-each=3`, 2 workers, Chromium desktop, Chromium mobile, Firefox desktop, WebKit desktop):

```text
60 passed
```

Earlier runs against `next dev` were flaky when the dev server recompiled under load (empty page, Next error overlay). Those runs are not the result above. The production server run is the one that counts.

## SentinelOps 2.0

Recorded after the open-investigation change. Alembic is at `0002 (head)`. The earlier 29-test run is the sandbox suite; the counts below include the new open-investigation tests.

```text
docker compose exec -T api python -m pytest tests -q --tb=line
```

- pytest: 35 passed, then 35 passed, then 35 passed

```text
docker compose exec -T api python -m ruff check app tests
docker compose exec -T api python -m mypy app
```

- ruff: all checks passed
- mypy: success, 54 source files

`pnpm build` in `frontend` completed, including TypeScript. Playwright against `next start` on port 3000 (`PLAYWRIGHT_NO_SERVER=1`, `--repeat-each=3`, Chromium desktop, Chromium mobile, Firefox, WebKit):

```text
72 passed (3.8m)
```

## Dependency scan

`pip-audit` on the original image reported advisories in pip 25.0.1 only. After `python -m pip install --upgrade pip>=26.2` in that environment, `pip-audit` reported no known vulnerabilities. The Dockerfile upgrades pip the same way before installing the app. `pnpm audit --audit-level=high` reported no known vulnerabilities.

## Not claimed

- A live Groq completion. The demo and the tests used deterministic mode.
- Visual snapshot files. Overflow and accessible-name checks are what ran.
- A production deploy.
