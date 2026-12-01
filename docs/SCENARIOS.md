# Investigation scenario lab

The lab in `backend/scenarios/` checks investigations. It is a CLI and a pytest suite. It is not a production route, and it does not replace `POST /evaluations/runs`.

## Isolation

Each scenario has a seed. The same seed produces the same files. Ground truth is a sibling record: cause, alternatives, and the scenario id. The runner uploads only the evidence files and the public title and description. Those public strings describe symptoms. A leak check fails if a cause slug or the scenario id appears in an uploaded byte, a filename, or the incident create body. Symptom text the engine must see, such as `too many clients already`, is allowed.

The evaluator reads the finished report and the ground-truth record after the run. It does not participate in the investigation.

## What is scored

Each dimension reports a numerator, a denominator, and the method. There is no single accuracy percentage. A material unsupported claim fails the scenario even when the category matches.

- Leading hypothesis: supported when the evidence is sufficient, uncertain when it is not, independent causes kept apart, symptoms not promoted.
- Citations: every evidence id exists and the cited text is non-empty. This is a structural check. It does not judge paraphrases.
- Causal edges: evidence present, time order valid, unknown timezone left unknown, correlation not labeled established, no cycles, independent causes not joined.
- Contradictions and missing telemetry disclosed.
- Calculations recomputed from stored evidence text.
- Recovery: partial versus complete, recurrence, unresolved symptoms.
- Recommendations cite evidence, separate diagnosis from remediation, include a confirm-or-reject check, and stay `executable: false`.

## Commands

Offline scoring uses the deterministic engine directly. It is the fast unit path. It is not the application path.

```text
cd backend
python -m scenarios --list
python -m scenarios --offline
python -m scenarios --offline --split heldout
```

The application path needs a running API and worker with `LLM_PROVIDER=deterministic`. A project `.env` that sets `LLM_PROVIDER=groq` is what Compose interpolates. CI has no project `.env`, so Compose uses deterministic. A Groq run can stop at `awaiting_input`, which this scorer does not treat as a finished investigation.

```text
python -m scenarios --api http://localhost:8000 pool-exhaustion
python -m scenarios --api http://localhost:8000 redis-outage
```

Omit the id to run every scenario in the selected split. The full 23 scenarios plus the 15 transforms are a local command. CI runs two HTTP scenarios, `pool-exhaustion` and `redis-outage`, plus the unit tests.

A failed report is JSON on stdout. `overall` is `pass` or `fail`, and `checks` lists the dimension that failed. The process exits 1 when any scenario fails.

## Transforms

`backend/scenarios/transforms.py` has 15 transforms: shuffle, duplicate, harmless wording, noise, split, merge, timezone, clock skew, remove, contradict, late deploy, reword, low severity, irrelevant error, and malformed. Factual comparison uses evidence ids, support labels, calculations, and causal edges. A wording change is not a failure. `remove` and `contradict` are expected to change the finding.

## What CI runs

The backend job runs the unit tests, including generation, leak checks, evaluator math, transforms, and provider-stub rejection. The Compose job runs the two-scenario HTTP smoke, `ops/test_redis_restart.sh`, and `ops/test_worker_sigterm.sh`.

`ops/test_redis_volume_loss.sh` deletes the Redis volume. It is not in CI. After that deletion the queue and counters are gone. Postgres rows remain.

This lab is not a production deployment. The release workflow builds an image and does not push or deploy.
