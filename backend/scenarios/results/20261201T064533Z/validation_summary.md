# SentinelOps 9.0 validation

Run id: `20261201T064533Z`

This file separates local execution, CI, staging, and production. A passing local command is not a GitHub Actions run and not a staging deployment.

## Local execution

| Check | Result |
| --- | --- |
| Ruff `app tests scenarios` | Passed |
| Mypy | Passed, 69 files |
| Unit pytest | 146 passed, 14 deselected. 8.2 was 134. The extra tests are in `tests/test_production.py`. |
| Integration pytest | 14 passed, 146 deselected, 0 skipped, on the Compose network |
| Live HTTP scenarios | 23 passed, 0 failed |
| Transforms | 15 passed, 0 failed |
| Citation ids on those runs | 79/79 |
| Claim support on those runs | 79/79. Method: token overlap, verbatim span, recomputed number, or causal-edge membership |
| Unsupported material claims | 0 |
| Adversarial citation fixture | Ids 8/8 valid. Claim support 0/8. Unsupported material claims 8, which is the expected failure count |
| Checkpoint resume | Pass. Run `ce8a226a-8802-4ad0-a442-150d3e8d9e0f` finished `needs_evidence`. Idle transactions 0. Resumed 1. One agent run, one report, 0 duplicated specialist tasks |
| Same-host backup | Pass. sha256 `fc01e34d39393fd08e97f00beea7761739dac99c303282dd2978172288ff3c38`. Copy 3s. Restore 5s. Tables 41/41. Agent runs 191/191. Primary database left in place |
| S3 client | Unit test passed against an in-process server. A failed upload left the previous object. A bad checksum was not saved |
| MinIO profile | Not started. Image pull failed. Port in Compose is `127.0.0.1:9010` because another project already uses 9000 |
| pip-audit | No known vulnerabilities found |
| Secret scan | Passed |
| Frontend | `tsc`, eslint, Vitest 37, and `next build` passed |
| Load sample | Local only. 8 workers, 10 seconds, 988 requests, 0 errors, about 98 requests/second. p50 74 ms, p95 162 ms, p99 318 ms. Not a cloud measurement |
| Playwright | First full run: 37 passed, 3 failed. The failures were a 15s wait for the Evaluation lab heading on Chromium and a WebKit sign-in click that did not become stable within 60s. An isolated rerun of those cases passed 6/6. Firefox passed in the first run |

## Not executed

| Check | Why |
| --- | --- |
| GitHub Actions | `gh` is not installed. No run URL exists |
| Image vulnerability scan | Trivy is in the workflow and was not run here |
| pnpm audit | Not run in this session |
| Live Groq suite | The regression API used `LLM_PROVIDER=deterministic`. The process environment did not export `GROQ_API_KEY`. The settings file does contain a key. No live request was sent. Fake-provider tests passed |
| Off-host backup and restore | No remote bucket. MinIO could not be pulled |
| Staging smoke | No staging host, registry login, or Vercel project |
| Production deployment | Not attempted |

## Readiness

| Category | Label |
| --- | --- |
| Architecture | Locally verified. `docs/PRODUCTION_ARCHITECTURE.md` matches the tree |
| CI | Implemented, not verified. The workflow was not executed on GitHub |
| Release engineering | Implemented, not verified. The manual workflow pushes to GHCR and does not deploy. No image was pushed |
| Observability | Locally verified. JSON logs, `/metrics`, `/health`, `/ready`, and a 401 from `/diagnostics` without a session |
| Security | Locally verified for the tests that ran. Image scan and a production host were not |
| Tenant isolation | Locally verified. Existing integration coverage passed, and storage keys cannot escape an organization prefix |
| Disaster recovery | Locally verified for a same-host copy and restore. Off-host recovery is not started |
| LLM reliability | Implemented, not verified against a live provider. Deterministic runs remain the authority for the 23 scenarios |
| Staging | Not started |
| Performance | Locally verified for the 10 second sample above. Not a production capacity test |
| Documentation | Locally verified. Runbooks are in `docs/OPERATIONS.md`, `docs/DEPLOYMENT.md`, `docs/DISASTER_RECOVERY.md`, `docs/SECURITY.md`, `docs/INCIDENT_RESPONSE.md`, and `docs/SLO.md` |

SentinelOps is not production-ready. There is no production deployment, no executed GitHub Actions run, and no off-host restore.
