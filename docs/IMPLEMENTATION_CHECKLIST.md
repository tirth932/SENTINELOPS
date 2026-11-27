# Implementation checklist

Status is updated after the commands in `docs/TESTING.md` are run in this workspace. “Code present” is not the same as “verified”.

| Phase | Scope | Code | Verified |
| --- | --- | --- | --- |
| 0 | Git repo, ignore rules, env examples, docs | yes | docs match the code |
| 1 | Compose, FastAPI health, Next.js tokens, CI | yes | API health 200, worker and MCP started |
| 2 | Auth, shell, theme, dashboard, loading and error | yes | Playwright sign-in and navigation |
| 3 | Models, Alembic, sessions, incidents, seed | yes | demo login and incident list |
| 4 | Providers, registry, LangGraph, worker, SSE | yes | pytest 29 x3; INC-1042 ran on the worker |
| 5 | Memory policy, hybrid rank, blast radius, explorer UI | yes | Memory page rendered; policy covered by unit tests |
| 6 | MCP, dry-run, interrupt approvals, recovery | yes | approval resumed the run and recovery passed |
| 7 | 12 scenarios, eval lab UI, optional OTEL | yes | scenarios scored in pytest; lab page renders; eval API is inline |
| 8 | Command center, incident workspace, service map, settings | yes | Playwright across those routes |
| 9 | pytest x3, Playwright, audits, build | yes | see REGRESSION.md |
| 10 | README, twelve docs, Vercel config, deploy notes | yes | README plus docs/*.md and frontend/vercel.json |

## SentinelOps 2.0 coupling (before the open-investigation change)

These are the points that locked the product to the simulator. Later rows in this file record what replaced them.

- Incident create required `scenario_key`. `IncidentIn` rejected any body that was not a known scenario, and the incidents page was a scenario picker.
- `choose_plan` in `backend/app/agents/planning.py` selected analysts with keyword lists (`500`, `cpu`, `deploy`). The supervisor never called a model.
- `execute_run` bound every incident to `scenario_key or "unknown"` and read synthetic telemetry.
- `incidents.service_id` was required, so a report could not exist without a catalog service.
- There was no attachment table, no object storage, and no vision or document agent.
- Alembic `0001` stays as history. Later columns are added in `0002` without dropping data.

## SentinelOps 2.0

- Real create does not take `scenario_key`. Sandbox create is `POST /sandbox/incidents` and is labelled in the UI.
- `0002` adds nullable `service_id`, `mode`, context columns, `attachments`, `extraction_jobs`, and `connector_configs`.
- Real runs do not bind the simulator. Without a Groq key they stop as `model_mode=unconfigured`.
- Uploads are allowlisted, stored on disk, and extracted by the worker.
- Connectors stay `not_configured`.
- Verified in this workspace: pytest 35 passed three times, ruff clean, mypy clean on 54 files, Alembic at `0002`, Playwright `--repeat-each=3` 72 passed against `next start`.

## Phase notes

- Phase 0 documents match the code: deterministic fallback, hash embeddings, inline evaluation, SQL blast radius.
- Phase 4 tests live in `backend/tests/test_workflow.py` and `test_units.py`.
- Phase 7 ground truth is `EXPECTATIONS` in `app/evaluation/expectations.py`. Agents do not import it.
- Phase 8 pages: dashboard, incidents, incident tabs, services, memory, evaluations, settings.
