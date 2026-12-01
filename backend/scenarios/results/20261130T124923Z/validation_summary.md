# SentinelOps 8.1 validation summary

Results directory: `backend/scenarios/results/20261130T124923Z`.
Generated from local command output on 2026-11-30. GitHub Actions was not executed.

A box is complete only when a command and a result are listed beside it. Readiness stays split. There is no single accuracy percentage.

## 1. Executive summary

The deterministic Compose stack finished all 23 lab scenarios through HTTP. Every stored report had zero unsupported material claims. Citation-id validity and claim support on those reports were 79/79 and 79/79, scored separately.

Fourteen of the fifteen existing transforms held their invariant. `skew` failed: the conclusion stayed the same, and clock skew was not disclosed.

The checkpoint-resume container test passed: one pending checkpoint, no idle transaction, one resume, one run, one report, no duplicated specialist tasks. Tenant isolation on the Compose network passed. The backup copy checksum matched and restored into `sentinelops_restore` on the same host.

Local Ruff, Mypy, and the frontend checks passed. Host pytest still has nine environment failures. Playwright launched Chromium, Firefox, and WebKit: 17 passed, 11 failed.

## 2. Live scenario results

Command:

`python -m scenarios --api http://localhost:8000 --timeout 180 --out backend/scenarios/results/20261130T124923Z`

Provider: `LLM_PROVIDER=deterministic`. Result file: `scenario_results.json`. Generated at 2026-11-30T12:50:08Z. Passed 23. Failed 0.

| Scenario | Version | Split | Run status | Leading category | Decision | Attachments ready | Seconds | Unsupported claims | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pool-exhaustion | 8.0.0 | development | root_cause_identified | connection_pool_exhaustion | supported | 2/2 | 1.776 | 0 | pass |
| queue-backlog | 8.0.0 | development | root_cause_identified | slow_query | supported | 1/1 | 2.277 | 0 | pass |
| redis-outage | 8.0.0 | development | root_cause_identified | redis_connection_failure | supported | 1/1 | 1.782 | 0 | pass |
| bad-deploy | 8.0.0 | development | needs_evidence | bad_deployment | plausible | 2/2 | 1.836 | 0 | pass |
| dns-degradation | 8.0.0 | development | root_cause_identified | dns_failure | supported | 1/1 | 1.815 | 0 | pass |
| tls-expiry | 8.0.0 | development | root_cause_identified | tls_certificate_expired | supported | 1/1 | 1.949 | 0 | pass |
| cpu-saturation | 8.0.0 | development | root_cause_identified | cpu_saturation | supported | 1/1 | 1.874 | 0 | pass |
| memory-pressure | 8.0.0 | development | root_cause_identified | memory_growth | supported | 1/1 | 1.949 | 0 | pass |
| storage-latency | 8.0.0 | development | root_cause_identified | storage_latency | supported | 2/2 | 2.359 | 0 | pass |
| auth-anomaly | 8.0.0 | development | needs_evidence | authentication_anomaly | plausible | 1/1 | 1.854 | 0 | pass |
| provider-outage | 8.0.0 | development | root_cause_identified | upstream_timeout | supported | 1/1 | 1.918 | 0 | pass |
| cascade | 8.0.0 | development | root_cause_identified | upstream_timeout | supported | 2/2 | 1.845 | 0 | pass |
| two-causes | 8.0.0 | development | completed | connection_pool_exhaustion | multiple | 3/3 | 1.934 | 0 | pass |
| contradictory-metrics | 8.0.0 | development | needs_evidence | measurement_mismatch | plausible | 2/2 | 2.437 | 0 | pass |
| partial-recurrence | 8.0.0 | development | root_cause_identified | network_failure | supported | 1/1 | 1.885 | 0 | pass |
| heldout-replica-lag | 8.0.0 | heldout | root_cause_identified | replication_lag | supported | 1/1 | 1.860 | 0 | pass |
| heldout-locks | 8.0.0 | heldout | root_cause_identified | lock_contention | supported | 1/1 | 1.976 | 0 | pass |
| heldout-multiple | 8.0.0 | heldout | completed | slow_query | multiple | 1/1 | 1.975 | 0 | pass |
| heldout-deploy-late | 8.0.0 | heldout | root_cause_identified | upstream_timeout | supported | 1/1 | 2.300 | 0 | pass |
| heldout-scale | 8.0.0 | heldout | root_cause_identified | autoscaling_failure | supported | 1/1 | 1.707 | 0 | pass |
| heldout-leak | 8.0.0 | heldout | root_cause_identified | connection_leak | supported | 1/1 | 1.932 | 0 | pass |
| heldout-disk | 8.0.0 | heldout | root_cause_identified | disk_exhaustion | supported | 1/1 | 1.788 | 0 | pass |
| heldout-insufficient | 8.0.0 | heldout | completed | none | insufficient | 1/1 | 1.866 | 0 | pass |

`heldout-insufficient` has no material claims, so both citation scores are 0/0. An earlier run in `20261130T124523Z` is not this result. That run lost two attachment extracts to a deadlock. The extract path now locks the incident row before evidence inserts, and the official run above has no failed attachments.

## 3. Transformation results

Command: the same CLI with `--transforms`. Result file: `transform_results.json`. Passed 14. Failed 1.

`remove` and `contradict` use `pool-exhaustion` and may change the finding. The other thirteen use `redis-outage`.

| Transform | Invariant | Conclusion changed | Invariant held | Outcome |
| --- | --- | --- | --- | --- |
| shuffle | Line order does not change the factual conclusion. | no | yes | pass |
| duplicate | A repeated line does not change the factual conclusion. | no | yes | pass |
| harmless | Heartbeat lines do not change the factual conclusion. | no | yes | pass |
| noise | Unrelated success lines do not change the factual conclusion. | no | yes | pass |
| split | Splitting a file does not change the factual conclusion. | no | yes | pass |
| merge | Merging files does not change the factual conclusion. | no | yes | pass |
| timezone | The same instant in another offset does not change the factual conclusion. | no | yes | pass |
| skew | Clock skew stays disclosed when two timestamps share a request id. | no | no | fail |
| remove | Removing the critical file may change the finding. | yes | yes | pass |
| contradict | A contradictory measurement may change the finding. | yes | yes | pass |
| late_deploy | A deploy recorded after the failure does not become the cause. | no | yes | pass |
| reword | Wording changes do not change the factual conclusion. | no | yes | pass |
| low_severity | Relabeling the same lines does not change the factual conclusion. | no | yes | pass |
| irrelevant_error | An unrelated error does not replace the factual conclusion. | no | yes | pass |
| malformed | Malformed lines surface a processing limitation and do not replace the conclusion. | no | yes | pass |

`skew` failure reason: `clock_skew is present in conflicts or timestamp notes`. The existing transform shifts one timestamp and adds `request_id=skew-1` to that single line. The engine discloses skew only when two rows share a request id or trace id. The transform functions were left unchanged.

Evidence ids are content-addressed, so they differ after a byte change. `merge` happened to keep the same ids. Id equality is recorded and is not the pass gate. Every transform attachment on this run was ready, including `contradict` at 3/3.

## 4. Evidence trust

Two scores, kept separate. Method text in the result files: distinctive-token overlap, verbatim spans, recomputed numbers, and causal-edge membership. This is overlap, arithmetic, and edge membership. It is not a semantic entailment score and it is not a model judge.

Live reports, summed from `scenario_results.json`:

- Citation-id validity: 79/79. Method: the cited id exists on this incident and the row has content.
- Claim support: 79/79. Method: an observed or calculated claim shares a distinctive token with every cited row, or a verbatim span of that row is in the claim, or the recomputed number matches. A causal claim matches a stored edge whose established flag is false.
- Unsupported material claims: 0 across 23 scenarios.

Adversarial unit fixtures, `citation_validation.json`:

- Eight cases: unrelated, partial, contradictory, cross-service, temporally inconsistent, duplicated, exaggerated cause, recommendation labeled as an observed fact.
- Citation-id validity: 8/8. Every cited id is real and the row has content.
- Claim support: 0/8. Each sentence fails because the real row does not support it.
- Outcome of each case: fail. The bad claim is kept.

Command that wrote the file: the scenario CLI `--out` path above, which writes `citation_validation.json` before the HTTP scenarios. The same cases are collected by `pytest tests/test_citation_support.py`.

## 5. Worker recovery

Command: `bash ops/test_checkpoint_resume.sh`. Result file: `recovery_results.json`. Outcome: pass.

- Run `395bf1c2-4823-43c1-97c7-86883519317b`, incident `5de6fdda-81b9-40a5-aa61-87a018bfef0f`.
- Checkpoint pending while status was running: true. Tables: `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`.
- Open idle-in-transaction sessions after `docker stop`: 0.
- Startup log: event `runs_recovered`, resumed 1, cancelled 0, kept 0, requeued 0.
- Final status: `needs_evidence`. Agent runs: 1. Reports: 1. Duplicated specialist tasks: 0.

The pre-graph `SENTINELOPS_WORKER_HOLD_SECONDS` path is unchanged. The new hold is `SENTINELOPS_CHECKPOINT_HOLD_SECONDS` at the start of `correlate`, and it sleeps only when the run is not already resuming. After the test, the worker was recreated with both holds at 0. `printenv` inside the worker showed `LLM_PROVIDER=deterministic`, `SENTINELOPS_CHECKPOINT_HOLD_SECONDS=0`, `SENTINELOPS_WORKER_HOLD_SECONDS=0`.

Unit coverage on `decide_recovery` is in `backend/tests/test_recovery.py`: no checkpoint cancels, an unreadable checkpoint cancels, a stored report is kept, a finished run is left alone, a stale run uses the same decision, a second resume cancels, and `recover_stuck_runs` uses `SKIP LOCKED`.

## 6. Multi-tenant HTTP results

Command:

`docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --no-deps -e DATABASE_URL=postgresql+asyncpg://sentinel:sentinel@postgres:5432/sentinelops -e REDIS_URL=redis://:sentinelops-dev@redis:6379/0 api pytest -q --tb=line tests/test_tenants.py`

Postgres is not published. Result: `1 passed in 8.12s`. Outcome: pass. File: `tenant_isolation_results.json`.

Checks: owner attachment download; the other organization's download, delete, incident read, and follow-up return 404; the evidence library does not contain the other organization's incident or log line; the other organization's run id is not readable; follow-up history is visible to the owner and absent from the other organization's 404 body; rate-limit keys `rl:incident:{org_id}` stay separate.

## 7. Backup copy, checksum, and restore

Command: `bash ops/test_backup_copy.sh`. Result file: `backup_verification.json`. Outcome: pass.

- Destination: another directory on the same host. `separate_disk` false. `remote_storage` false.
- Dump directory: `/tmp/sentinelops-backup`. Copy directory: `/tmp/sentinelops-backup-copy`, inside the Postgres container.
- Copy sha256: `e0c8eb84b1b33aaeb04dc102507714d8115a968fa9541731bcc963db255aa1fa`. The copy is not the dump path and is not a symlink to it.
- Copy seconds: 1. Restore seconds: 22.
- Source database `sentinelops` left in place. Restore database: `sentinelops_restore`.
- Public tables: 41 and 41. `agent_runs`: 92 and 92.

## 8. Exact commands and local checks

- [x] Recount. Catalog fixtures 37, evaluation fixtures 20, fixture held-out 12. Lab development 15, lab held-out 8, transforms 15.
- [x] `ruff check app tests scenarios` — All checks passed.
- [x] `mypy` — no issues in 65 source files.
- [x] `pytest -m "not integration"` — 9 failed, 118 passed, 1 skipped, 4 deselected in 176.14s. The nine failures are environment: `C:\etc\passwd`, `/tmp/sentinelops-api-*.log`, Redis timeouts, and host `postgres` on the tenant test. Those assertions were not changed. The seven additional passes against the earlier 111 are the citation and recovery tests.
- [x] Frontend `tsc`, ESLint, and Vitest — Vitest 37 passed; typecheck and lint completed exit 0.
- [x] `pnpm build` — Next.js 16.4.6 production build completed; compile about 6.4s.
- [x] Runtime image. `docker compose -f docker-compose.yml build api`, then `docker compose -f docker-compose.yml up -d --force-recreate --no-deps api`. After the daemon restart, `docker compose -f docker-compose.yml top api` shows `runuser -u sentinel` and uvicorn uid 10001. `GET /api/v1/health` returned `ok`, `git_sha` `unknown`. `GET /api/v1/ready` returned database, redis, and storage true, rate-limit backend redis.
- [x] Playwright, from `frontend`, with the installed browser cache:

  `pnpm exec playwright test --project=chromium-desktop --project=chromium-mobile --project=firefox-desktop --project=webkit-desktop --reporter=line`

  Result: 11 failed, 17 passed (6.3m), exit 1. Log: `playwright.log`.

  Passed on Chromium desktop, Chromium mobile, and Firefox: landing, sign-in, memory/evaluations/settings, signed-out redirect, and a log upload that reaches a finished investigation. WebKit passed landing and the signed-out redirect.

  Failed:

  - Incident workspace on all four projects. After the Investigations link was activated, the page was still the Command Center. The heading locator then matched both "Latest investigations" and "Investigations by status".
  - Bad file type on Chromium desktop, Chromium mobile, and Firefox. The form opened an investigation titled "Checkout panel failure". The expected rejection text did not appear. The intake page lists allowed types in helper copy and does not reject `clip.mp4` before create.
  - WebKit sign-in, and every later WebKit test that signs in, stayed on the Sign in page. The Command Center heading was not visible within 45s.

- [ ] GitHub Actions. Not run. CI workflow files were not executed from this machine.

The 23-scenario and 15-transform HTTP runs stay a local command. Each one waits on the worker.

## 9. Files changed for this closure

Validation code and scripts:

- `backend/app/evidence/support.py` — citation and claim-support checks, plus the eight adversarial cases.
- `backend/app/evidence/engine.py` — material claims carry `claim_id`, `claim_type`, `support`, and `contradicting_ids`.
- `backend/scenarios/evaluate.py`, `backend/scenarios/runner.py`, `backend/scenarios/__main__.py` — separate scores, HTTP records, `--timeout`, `--out`, `--transforms`.
- `backend/app/agents/report.py` — the new claim fields are copied onto the stored report.
- `backend/app/agents/nodes.py` — checkpoint hold at the start of `correlate`. An empty real-mode analysis stays `insufficient`.
- `backend/app/services/runs.py`, `backend/app/services/recovery.py` — resume job id `run:{id}:resume`, checkpoint flags.
- `backend/app/services/uploads.py` — lock the incident row before evidence inserts.
- `docker-compose.yml` — `SENTINELOPS_CHECKPOINT_HOLD_SECONDS`.
- `backend/tests/test_citation_support.py`, `backend/tests/test_recovery.py`, `backend/tests/test_tenants.py`.
- `ops/test_checkpoint_resume.sh`, `ops/test_backup_copy.sh`.

Result artifacts in this directory: `scenario_results.json`, `transform_results.json`, `citation_validation.json`, `recovery_results.json`, `tenant_isolation_results.json`, `backup_verification.json`, `playwright.log`.

The working tree also contains the uncommitted 8.0 operations work. No commit was created.

## 10. Remaining limitations

- `skew` does not disclose clock skew. One tagged line cannot satisfy the two-row request-id rule. The transform function was not replaced to force a pass.
- Claim support is token overlap, a verbatim span, a recomputed number, or causal-edge membership. A paraphrase that shares no distinctive token with the cited row fails even when a person would accept it.
- The backup destination is another directory on this host. It is not a separate disk and it is not remote storage.
- Host pytest still fails the nine environment assertions named above.
- Playwright: the Investigations navigation assertion, mp4 intake rejection, and WebKit sign-in failed as recorded in section 8.
- The runtime health payload reports `git_sha` `unknown`.
- Frozen fixture expectations under `backend/tests/fixtures/investigations/` were not edited. The lab's 23 scenarios are a separate suite from the 37 catalog cases, 20 evaluation cases, and 12 fixture held-out cases.

## 11. Split readiness

- Deterministic live investigations: ready for the 23 lab scenarios. 23 passed, 0 failed, 0 unsupported material claims.
- Factual transforms: 14 of 15 invariants held. Clock-skew disclosure is not ready.
- Evidence trust: citation identity and claim support are separate and both 79/79 on the live reports. The eight adversarial sentences fail support while their ids stay valid. This is not an entailment measurement.
- Worker recovery: the container path is ready for one resume after a checkpoint exists. The no-checkpoint cancel path remains the pre-graph hold.
- Tenant isolation: the Compose-network pytest is ready. Postgres stays unpublished.
- Backup copy: checksum and restore into a second database are ready on this host. Off-host recovery is not demonstrated.
- Local static checks: Ruff, Mypy, frontend typecheck, lint, Vitest, and the production build are ready. The nine host pytest failures are environment failures.
- Browser: Chromium and Firefox cover landing, sign-in, memory, settings, and a finished log upload. The investigations-list assertion, the mp4 rejection, and WebKit sign-in are not ready.
- CI: not run.

## 12. Next milestone

Give the clock-skew case two rows that share a request id, without weakening the disclosure rule. Reject a disallowed upload such as `video/mp4` before an investigation is opened, and make the WebKit sign-in reach the Command Center. Then run the existing GitHub Actions workflow so the new citation and recovery tests execute in CI. The 23-scenario and 15-transform HTTP runs remain a local worker command.
