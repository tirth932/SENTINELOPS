# Service levels

Proposed numbers are planning figures. They are not measured service levels. Measured numbers come from a named run on a named machine.

## Proposed

These are the first figures an operator can adopt after a staging deployment has been measured. They are not in force.

| Indicator | Proposed target | Window |
| --- | --- | --- |
| API availability | 99% of `/ready` checks succeed | 30 days |
| API latency | 95% of `/health` under 300 ms | 30 days |
| Upload acceptance | 99% of sniffed, in-limit uploads stored | 30 days |
| Evidence extraction | 99% of accepted text logs reach `ready` | 30 days |
| Investigation completion | 99% of queued runs reach a terminal status | 30 days |
| Queue delay | 95% of jobs start within 30 seconds while the worker is up | 30 days |
| Provider | Narration failure leaves the deterministic report | each run |
| Restore drill | A checksum-verified restore into a separate database | each quarter |

Terminal statuses include `root_cause_identified`, `needs_evidence`, `awaiting_configuration`, `failed`, `partially_completed`, `completed`, and `cancelled`. `awaiting_configuration` is a finished run when no file and no live model are configured. It is not a successful root-cause finding.

## Measured

8.2 on this workstation, directory `backend/scenarios/results/20261201T054627Z`:

- 23 of 23 live HTTP scenarios passed.
- 15 of 15 transforms passed.
- Citation ids 79 of 79. Claim support 79 of 79. Unsupported material claims 0. Claim support is token overlap, a verbatim span, a recomputed number, or causal-edge membership.
- Playwright 40 of 40.
- Unit pytest 134 passed. Integration pytest 14 passed.
- Same-host backup copy about 2 seconds. Restore into `sentinelops_restore` about 3 seconds.
- One `/ready` request was 0.054 seconds. Twenty host `curl` processes against `/health` took 1.261 seconds including process start. That is not a server latency percentile.

The 9.0 load sample is in `backend/scenarios/results/20261201T064533Z/load_test_results.json`. On this workstation, 8 workers for 10 seconds against `/health` and `/ready` made 988 requests, 0 errors, about 98 requests per second. p50 was 74 ms, p95 was 162 ms, and p99 was 318 ms. That is not a cloud capacity result.

No staging or production measurement exists. Do not publish the proposed table as an achieved SLO.
