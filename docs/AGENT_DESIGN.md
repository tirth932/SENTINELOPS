# Agent design

The investigation is a LangGraph `StateGraph` over a typed `IncidentState`. Specialist agents fan out with `Send`. The checkpointer is `AsyncPostgresSaver`. The thread id is the run id.

## Nodes

| Node | Job |
| --- | --- |
| `supervisor` | Classify the report and choose analysts |
| `log_analyst` | Cluster logs and ignore instruction-like lines |
| `metrics_analyst` | Z-score style metric anomalies |
| `trace_analyst` | Critical-path spans |
| `deployment_investigator` | Correlate deploys with the symptom window |
| `correlate` | Build hypotheses with supporting, contradicting, and missing evidence ids |
| `verifier` | Accept, request one more round, or stop |
| `remediation_planner` | Pick a tool and dry-run it |
| `approval` | `interrupt()` until a human decision |
| `execute` | Call the remediation tool only after approval |
| `recovery` | Re-read health through the read tools |
| `reporter` | Write the incident report |
| `memory_writer` | Apply the memory policy gate |

HTTP 5xx reports fan out to all four analysts. A CPU-only report uses metrics and logs. The verifier allows at most two investigation rounds. Each registry has a tool-call budget (at least 8 on the worker). The graph recursion limit is 50.

## Contracts

Each specialist returns structured findings. Hypotheses carry evidence ids. The reporter extracts claims and drops citations whose evidence id is not in state. The exact insufficient-evidence sentence is:

`Insufficient evidence to determine the root cause.`

Model self-reported confidence is not shown as a calibrated probability.

## Human decisions

The interrupt payload contains the tool name, arguments, reason, risk, impact, rollback, and the dry-run result. The resume value is one of:

- `approve` — execute, then verify recovery
- `reject` — skip execution and write the report
- `request_changes` — skip execution and escalate

Nothing in the executor path runs when the decision is not `approve`.

## Honest mode

`DeterministicProvider` is labelled in run metadata (`rules-v1`). It does not pretend to be a hosted model. When `LLM_PROVIDER=groq` and `GROQ_API_KEY` is set, the same nodes call Groq for narrative text only. Analyzers still produce the evidence.
