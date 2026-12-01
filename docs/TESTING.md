# Testing

## Backend

Unit and workflow tests live in `backend/tests`. They run the graph with `DeterministicProvider` and an in-memory telemetry store. They do not call Groq and do not need Postgres.

```bash
cd backend
python -m pip install -e ".[dev]"
pytest -q --tb=line
```

The runtime image does not contain pytest. `docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --no-deps api pytest -q --tb=line` is the in-container form.

Repeat the suite three times:

```bash
docker compose run --rm --no-deps -e PYTHONPATH=/app api pytest -q --count=1
```

If `pytest-repeat` is not installed, run the same `pytest -q` command three times. A retry is not a pass.

Live provider tests are marked `live` and are not part of the default run:

```bash
pytest -q -m live
```

Lint:

```bash
docker compose run --rm --no-deps -e PYTHONPATH=/app api ruff check app tests
```

## Frontend

```bash
cd frontend
pnpm exec tsc --noEmit
pnpm lint
pnpm exec vitest run
pnpm exec playwright test
```

Playwright covers the landing page, sign-in, command center, incidents, the incident workspace, the service map, memory, evaluations, and settings. A shared check fails the test if the page scrolls horizontally. Projects cover a desktop width and a phone width on Chromium. Firefox and WebKit are separate projects and need those browsers installed.

The strict pass used before release:

```bash
pnpm exec playwright test --repeat-each=3
```

## CI

`.github/workflows/ci.yml` runs ruff, pytest, frontend typecheck, lint, production build, and dependency audits. Playwright in CI uses Chromium against Compose.
