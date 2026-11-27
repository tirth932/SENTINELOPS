# Architecture

SentinelOps is a monorepo. The browser talks only to Next.js. Next.js proxies `/api/v1/*` to FastAPI so the session cookie stays first-party.

```mermaid
flowchart LR
  Browser --> NextApp["Next.js"]
  NextApp -->|"proxy /api/v1"| Api[FastAPI]
  Api --> Pg[("Postgres + pgvector")]
  Api -->|enqueue| RedisQ[(Redis)]
  RedisQ --> Worker[LangGraph worker]
  Worker -->|checkpoints and events| Pg
  Worker -->|pubsub| RedisQ
  Api -->|SSE replay| NextApp
  Worker --> Tools[ToolRegistry]
  Tools --> Sim[In-memory simulator]
  McpServer[MCP server] --> Tools
  Worker --> Llm["Groq or deterministic provider"]
```

## Processes

| Process | Role |
| --- | --- |
| `api` | HTTP, auth, CRUD, SSE, evaluation harness |
| `worker` | arq consumer. Runs and resumes LangGraph |
| `mcp` | Streamable HTTP tools on localhost:8001 |
| `postgres` | System of record, pgvector, LangGraph checkpoints |
| `frontend` | Next.js, run on the host in development and on Vercel in production |

The API does not execute the investigation graph. It inserts an `agent_runs` row and enqueues `run_investigation`. Approval resumes the same `thread_id` with `Command(resume=...)`.

## Events

`incident_events` is the source of truth. Rows are unique on `(incident_id, seq)`. The worker also publishes the same payload on Redis when a client is available. The SSE endpoint replays rows after `Last-Event-ID` (or `after`) and then polls. Model chain-of-thought is not stored or streamed. Events are short user-safe summaries.

## Providers

`ModelProvider` has two implementations:

- `GroqProvider` through `langchain-groq`, default model `llama-3.3-70b-versatile` (override with `GROQ_MODEL`)
- `DeterministicProvider`, a rule-based narrator used by tests and the evaluation lab

Specialist findings come from deterministic analyzers and tool results. The model, when configured, only phrases a summary. Both modes go through the same graph. Tests pin `model_mode=deterministic` in graph state.

## Simulator

Scenario worlds live in `app/simulator/worlds.py`. Physics in `app/simulator/physics.py` decides whether an action recovers a world. Agents do not import physics or the evaluation ground truth. The worker keeps an in-memory store and writes `sim_mutations` so the API process can show recovered health. Every simulated record is labelled.

## Boundaries that are intentional

- No shell access and no arbitrary SQL tools.
- Log text is untrusted data. Instruction-like lines are stripped before causal analysis.
- A2A cards exist in `app/a2a/` and are not used for in-process node calls.
- Embeddings default to a local hash embedder (384 dimensions). It is not a semantic model. `fastembed` is optional.
- Graph retrieval is a recursive SQL walk over `service_dependencies`, not a graph database.
