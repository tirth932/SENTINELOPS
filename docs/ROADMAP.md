# Roadmap

These items are not in the current build. They are listed so the gaps stay visible.

- Persist simulator telemetry in `sim_*` and share one store between the API and the worker, instead of in-memory worlds plus `sim_mutations`.
- Run the evaluation suite as an arq job. The lab currently scores inline in the API process and labels that fact.
- Replace the default hash embedder with fastembed in production, and add a Postgres-side hybrid query.
- Human approval workflow for procedural memory, including an editor in the UI.
- Optional live Groq evaluation suite (`pytest -m live`) in a protected CI job.
- A2A only if an external agent needs to call SentinelOps. Internal nodes stay function calls.
- Customer identity provider (OIDC) in place of the first-party password session.
- Screenshot archive under `docs/screenshots/` after a visual review on the deployed origin.
