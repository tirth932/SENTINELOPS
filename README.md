# SentinelOps

SentinelOps is an incident-command desk. A person opens an incident, a LangGraph workflow investigates simulated telemetry with real tool calls, and a human approves or rejects any remediation before it runs.

The product is a monorepo:

- `frontend/` — Next.js App Router UI
- `backend/` — FastAPI, the arq worker, and the MCP server
- `infrastructure` is Docker Compose at the repo root
- `docs/` — architecture, schema, security, and operations

Telemetry in this repository is **simulated** and labelled as such. The investigation graph, approvals, audit log, and recovery check are real code paths over that data.

## Local demo

Requirements: Docker, Node 22+, and pnpm.

```bash
cp backend/.env.example backend/.env
docker compose up --build
cd frontend
pnpm install
pnpm dev
```

Open http://localhost:3000 and sign in with the seeded account:

- email: `demo@sentinelops.dev`
- password: `SentinelDemo!2026`

`LLM_PROVIDER` defaults to `deterministic` in Compose so the demo runs with no API key. To use Groq, set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `backend/.env`, then recreate the API and worker. The key stays on the server. If Groq is selected and the key is empty, the API falls back to deterministic mode and the settings page says so.

## What a run does

1. The API stores the incident and enqueues an arq job.
2. The worker runs the LangGraph graph and checkpoints to Postgres.
3. Specialist agents call the tool registry (logs, metrics, traces, deploys, health, history, runbooks).
4. A verifier can accept a cause, ask for one more round, or stop with insufficient evidence.
5. A planner dry-runs a remediation. The graph interrupts until a person approves, rejects, or requests changes.
6. An approved action mutates the simulator. Recovery is checked by reading health again, not by trusting the tool result.
7. A policy gate writes memory. Procedures are not written automatically.

## Tests

Backend unit tests do not need a running database:

```bash
cd backend
python -m pip install -e ".[dev]"
pytest -q
```

The runtime image does not contain pytest. For an in-container run, use `docker compose -f docker-compose.yml -f docker-compose.dev.yml`.

Frontend:

```bash
cd frontend
pnpm exec tsc --noEmit
pnpm lint
pnpm exec playwright test
```

See `docs/TESTING.md` and `docs/KNOWN_LIMITATIONS.md`.
