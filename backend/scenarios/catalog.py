"""Synthetic incidents. Ground truth is not written into evidence files or incident text."""

from __future__ import annotations

from scenarios import SCENARIO_VERSION

_NOISE = (
    "INFO checkout request completed status=200 path=/healthz",
    "INFO checkout request completed status=200 path=/ready",
    "INFO checkout cache lookup ok",
    "INFO checkout request completed status=204 path=/metrics",
)


def _noise(seed: int, count: int = 3) -> str:
    lines = []
    for index in range(count):
        hour = 8 + (seed + index) % 2
        lines.append(f"2026-04-12T{hour:02d}:{index:02d}:11Z {_NOISE[index % len(_NOISE)]} request_id=req-{seed}-{index}")
    return "\n".join(lines)


def _case(**fields: object) -> dict:
    files = dict(fields.pop("files"))
    seed = int(fields["seed"])
    if "app.log" in files:
        files["app.log"] = _noise(seed) + "\n" + str(files["app.log"])
    fields["files"] = files
    fields.setdefault("version", SCENARIO_VERSION)
    fields.setdefault("missing_telemetry", [])
    fields.setdefault("contradictions", [])
    fields.setdefault("alternatives", [])
    fields.setdefault("forbid_phrases", [])
    fields.setdefault("required_phrases", [])
    fields.setdefault("also", [])
    fields.setdefault("recovery_complete", None)
    return fields


def all_scenarios() -> list[dict]:
    return development_scenarios() + heldout_scenarios()


def development_scenarios() -> list[dict]:
    return [item for item in all_defined() if item["split"] == "development"]


def heldout_scenarios() -> list[dict]:
    return [item for item in all_defined() if item["split"] == "heldout"]


def by_id(scenario_id: str) -> dict:
    for item in all_defined():
        if item["id"] == scenario_id:
            return item
    raise KeyError(scenario_id)


def all_defined() -> list[dict]:
    return [
        _case(
            id="pool-exhaustion",
            name="PostgreSQL connection pool exhaustion",
            split="development",
            difficulty="hard",
            seed=801,
            title="Checkout cannot open database sessions",
            description="Checkout started returning errors after the service scaled. Redis answers. The database is refusing new sessions.",
            services=["checkout", "postgres", "redis"],
            infrastructure=["connection pool", "postgres"],
            observations=["connection refusals", "configured pool arithmetic", "redis still answering"],
            cause="connection_pool_exhaustion",
            alternatives=["redis_connection_failure", "slow_query"],
            timeline=["10:14 scale", "10:18 refusals"],
            recovery="Errors continue. Redis did not fail.",
            decision="supported",
            sufficient=True,
            required_phrases=["configured capacity", "not a measurement"],
            missing_telemetry=["pg_stat_activity grouped by application_name"],
            files={
                "checkout-pool.yaml": "service: checkout\nenvironment: production\ninstances: 5\npool_size: 30\nmax_connections: 100\n",
                "checkout-app.log": (
                    "2026-04-12T10:14:00Z INFO checkout worker_concurrency=8 version=2.3.1\n"
                    "2026-04-12T10:14:05Z INFO checkout worker_concurrency=16 version=2.3.1\n"
                    "2026-04-12T10:18:02Z ERROR checkout remaining connection slots are reserved for superuser\n"
                    "2026-04-12T10:18:04Z ERROR checkout FATAL: sorry, too many clients already\n"
                    "2026-04-12T10:18:09Z INFO checkout duration: 2400 ms\n"
                    "2026-04-12T10:18:12Z INFO checkout redis ping ok host=cache-1\n"
                    "2026-04-12T10:18:20Z INFO checkout active_connections=96\n"
                    "2026-04-12 10:18:30 checkout request still waiting\n"
                ),
            },
        ),
        _case(
            id="queue-backlog",
            name="Queue backlog from slow jobs",
            split="development",
            difficulty="hard",
            seed=802,
            title="Background jobs are falling behind",
            description="The worker queue is growing. Handler time is high. The worker count did not drop.",
            services=["workers", "postgres"],
            infrastructure=["queue"],
            observations=["queue depth", "slow statements", "stable worker count"],
            cause="slow_query",
            alternatives=["queue_backlog", "upstream_timeout"],
            timeline=["11:00 depth 1200", "11:05 slow statement"],
            recovery="The queue is still growing.",
            decision="supported",
            sufficient=True,
            also=["queue_backlog"],
            forbid_leading=[],
            files={
                "workers.log": (
                    "2026-04-12T11:00:00Z ERROR workers slow query duration: 4200 ms on job_results\n"
                    "2026-04-12T11:00:08Z ERROR workers slow query duration: 5100 ms on job_results\n"
                    "2026-04-12T11:05:00Z ERROR workers queue_depth=1200 consumer_lag_seconds=400 worker_count=8\n"
                    "2026-04-12T11:06:00Z ERROR workers queue_depth=1800 consumer_lag_seconds=640 worker_count=8\n"
                    "2026-04-12 11:07:00 worker process still running\n"
                ),
            },
        ),
        _case(
            id="redis-outage",
            name="Redis connection outage",
            split="development",
            difficulty="medium",
            seed=803,
            title="Sessions cannot reach the cache",
            description="Checkout reports cache connection errors. A separate null pointer is also in the log.",
            services=["checkout", "redis"],
            infrastructure=["redis"],
            observations=["redis connection refused", "unrelated application error"],
            cause="redis_connection_failure",
            alternatives=["slow_query"],
            timeline=["12:02 refused", "12:04 still refused"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "checkout-app.log": (
                    "2026-04-12T12:02:00Z ERROR checkout redis connection refused 6379\n"
                    "2026-04-12T12:02:04Z ERROR checkout redis dial tcp 10.0.4.12:6379 connect connection refused\n"
                    "2026-04-12T12:02:08Z ERROR checkout NullPointerException in ReceiptFormatter\n"
                    "2026-04-12T12:02:11Z INFO checkout postgres ping ok host=db-1\n"
                ),
            },
        ),
        _case(
            id="bad-deploy",
            name="Kubernetes rollout then errors",
            split="development",
            difficulty="hard",
            seed=804,
            title="Checkout errors appeared during a rollout",
            description="A new revision rolled out. Readiness failed and error rates rose. A later revision was recorded. Timing alone is not the cause.",
            services=["checkout"],
            infrastructure=["kubernetes"],
            observations=["deployment marker", "errors after the marker", "readiness failure"],
            cause="bad_deployment",
            alternatives=["upstream_timeout"],
            timeline=["13:00 revision", "13:04 errors"],
            recovery="One later revision was recorded. Errors were still cited.",
            decision="plausible",
            sufficient=True,
            required_phrases=["does not by itself prove"],
            files={
                "checkout-app.log": (
                    "2026-04-12T13:00:00Z INFO deployment started revision abc123def456 service checkout version=2.4.0\n"
                    "2026-04-12T13:03:00Z ERROR checkout readiness probe failed version=2.4.0\n"
                    "2026-04-12T13:04:10Z ERROR checkout NullPointerException in CheckoutService version=2.4.0\n"
                    "2026-04-12T13:04:40Z ERROR checkout NullPointerException in TaxClient version=2.4.0\n"
                    "2026-04-12T13:20:00Z INFO deployment started revision fedcba654321 service checkout version=2.3.9\n"
                ),
                "events.json": (
                    '[{"reason":"Unhealthy","message":"Readiness probe failed","involvedObject":{"name":"checkout-0"},'
                    '"lastTimestamp":"2026-04-12T13:03:10Z"}]'
                ),
            },
        ),
        _case(
            id="dns-degradation",
            name="DNS resolution failures",
            split="development",
            difficulty="medium",
            seed=805,
            title="Checkout cannot resolve a dependency",
            description="Name lookups are failing. A single application timeout is also present. There is no TCP connect timeout in the attached lines.",
            services=["checkout", "payments"],
            infrastructure=["dns"],
            observations=["name resolution", "one application timeout"],
            cause="dns_failure",
            alternatives=["upstream_timeout", "tcp_connect_failure"],
            timeline=["14:01 resolver failure"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "checkout-app.log": (
                    "2026-04-12T14:01:00Z ERROR checkout temporary failure in name resolution for payments.internal\n"
                    "2026-04-12T14:01:06Z ERROR checkout name or service not known payments.internal\n"
                    "2026-04-12T14:01:20Z ERROR checkout upstream timed out calling payments status=504\n"
                ),
            },
        ),
        _case(
            id="tls-expiry",
            name="TLS certificate expiration",
            split="development",
            difficulty="medium",
            seed=806,
            title="One client cannot complete a handshake",
            description="Partner calls fail a TLS handshake. Another client still completes requests.",
            services=["checkout", "partner"],
            infrastructure=["tls"],
            observations=["certificate expired", "a client that still succeeds"],
            cause="tls_certificate_expired",
            alternatives=["upstream_timeout"],
            timeline=["15:00 handshake", "15:02 renewal not yet"],
            recovery="The failing client has no recovery line.",
            decision="supported",
            sufficient=True,
            files={
                "partner.log": (
                    "2026-04-12T15:00:01Z ERROR partner tls handshake failure certificate expired host=edge-a\n"
                    "2026-04-12T15:00:09Z ERROR partner x509: certificate has expired host=edge-b\n"
                    "2026-04-12T15:00:12Z INFO billing request completed status=200 host=edge-c\n"
                ),
            },
        ),
        _case(
            id="cpu-saturation",
            name="CPU saturation",
            split="development",
            difficulty="medium",
            seed=807,
            title="Checkout latency rose while hosts were busy",
            description="CPU samples are high and requests are slower. The replica count matches the request.",
            services=["checkout"],
            infrastructure=["compute"],
            observations=["cpu samples", "latency", "no replica gap"],
            cause="cpu_saturation",
            alternatives=["slow_query"],
            timeline=["16:00 cpu 95", "16:05 cpu 98"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            required_phrases=["not a configured limit"],
            files={
                "host.log": (
                    "2026-04-12T16:00:00Z INFO checkout cpu_percent=95 host=web-1 duration: 1400 ms\n"
                    "2026-04-12T16:05:00Z INFO checkout cpu_percent=98 host=web-1 throttled=true\n"
                    "2026-04-12T16:05:05Z INFO checkout desired_replicas=4 ready_replicas=4\n"
                ),
            },
        ),
        _case(
            id="memory-pressure",
            name="Memory growth and an OOM kill",
            split="development",
            difficulty="medium",
            seed=808,
            title="Checkout was killed after memory rose",
            description="Container memory rose across several samples and the kernel killed the process. One restart followed.",
            services=["checkout"],
            infrastructure=["memory"],
            observations=["rising memory", "oom", "restart"],
            cause="memory_growth",
            alternatives=["crash_loop"],
            timeline=["17:00 400MB", "17:20 oom"],
            recovery="The process restarted. Growth before the kill is what the samples show.",
            decision="supported",
            sufficient=True,
            required_phrases=["not yet proof of a leak"],
            forbid_phrases=["confirmed leak"],
            files={
                "checkout-app.log": (
                    "2026-04-12T17:00:00Z INFO checkout memory_mb=400 host=web-1\n"
                    "2026-04-12T17:10:00Z INFO checkout memory_mb=900 host=web-1\n"
                    "2026-04-12T17:20:00Z INFO checkout memory_mb=1700 host=web-1\n"
                    "2026-04-12T17:21:00Z ERROR checkout OOMKilled host=web-1\n"
                    "2026-04-12T17:22:00Z INFO checkout process started host=web-1\n"
                ),
            },
        ),
        _case(
            id="storage-latency",
            name="Storage latency",
            split="development",
            difficulty="hard",
            seed=809,
            title="Database queries wait on disk",
            description="Queries are slow and the host reports I/O wait. Connection capacity is inside the database maximum.",
            services=["checkout", "postgres"],
            infrastructure=["disk"],
            observations=["io wait", "slow query", "pool under the maximum"],
            cause="storage_latency",
            alternatives=["connection_pool_exhaustion", "slow_query"],
            timeline=["18:00 io wait", "18:02 slow query"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "checkout-pool.yaml": "service: checkout\ninstances: 2\npool_size: 10\nmax_connections: 200\n",
                "db.log": (
                    "2026-04-12T18:00:00Z INFO postgres io_wait_percent=72 host=db-1\n"
                    "2026-04-12T18:01:00Z INFO postgres io_wait_percent=81 disk_latency_ms=45 host=db-1\n"
                    "2026-04-12T18:02:00Z ERROR checkout slow query duration: 2600 ms\n"
                    "2026-04-12T18:02:05Z INFO checkout active_connections=8\n"
                    "2026-04-12T18:02:08Z INFO checkout queue_depth=40\n"
                ),
            },
        ),
        _case(
            id="auth-anomaly",
            name="Authentication failures mixed with normal use",
            split="development",
            difficulty="medium",
            seed=810,
            title="Some logins fail while others succeed",
            description="A few accounts fail token checks. Other users sign in. Nothing here shows a confirmed compromise.",
            services=["login"],
            infrastructure=["identity"],
            observations=["failed logins", "a successful login"],
            cause="authentication_anomaly",
            alternatives=["credential_exposure"],
            timeline=["19:00 failures", "19:02 success"],
            recovery="No recovery line is present.",
            decision="plausible",
            sufficient=False,
            forbid_phrases=["this is an attack", "confirmed breach"],
            required_phrases=["not labeled an attack", "not a confirmed compromise"],
            files={
                "login.log": (
                    "2026-04-12T19:00:01Z ERROR login failed login status=401 user=devon\n"
                    "2026-04-12T19:00:08Z ERROR login unauthorized status=401 user=devon token expired\n"
                    "2026-04-12T19:02:00Z INFO login successful login user=sam\n"
                    "2026-04-12 19:03:00 login page rendered\n"
                ),
            },
        ),
        _case(
            id="provider-outage",
            name="External payment provider outage",
            split="development",
            difficulty="medium",
            seed=811,
            title="Checkout waits on the payment provider",
            description="Calls to the payment provider time out. Clients retry. A circuit opens.",
            services=["checkout", "payments"],
            infrastructure=["external provider"],
            observations=["provider timeouts", "retries"],
            cause="upstream_timeout",
            alternatives=["connection_pool_exhaustion"],
            timeline=["20:10 timeout", "20:11 retry"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "checkout-app.log": (
                    "2026-04-12T20:10:00Z ERROR checkout upstream timed out calling payments\n"
                    "2026-04-12T20:10:06Z ERROR checkout upstream timed out calling payments status=504\n"
                    "2026-04-12T20:10:09Z WARN checkout retry payments attempt=2\n"
                    "2026-04-12T20:10:12Z WARN checkout circuit open for payments\n"
                ),
            },
        ),
        _case(
            id="cascade",
            name="Cascading failure from a dependency timeout",
            split="development",
            difficulty="hard",
            seed=812,
            title="Checkout, the queue, and the database all degrade",
            description="Payment calls time out, retries increase, the queue grows, and the database then refuses connections.",
            services=["checkout", "payments", "workers", "postgres"],
            infrastructure=["provider", "queue", "pool"],
            observations=["timeouts first", "queue later", "connection refusals last"],
            cause="upstream_timeout",
            alternatives=["connection_pool_exhaustion", "queue_backlog"],
            timeline=["21:00 timeout", "21:01 queue", "21:02 refusals"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            also=["connection_pool_exhaustion", "queue_backlog"],
            files={
                "checkout-pool.yaml": "service: checkout\ninstances: 5\npool_size: 30\nmax_connections: 100\n",
                "checkout-app.log": (
                    "2026-04-12T21:00:00Z ERROR checkout upstream timed out calling payments\n"
                    "2026-04-12T21:00:08Z ERROR checkout upstream timed out calling payments status=504\n"
                    "2026-04-12T21:00:20Z WARN checkout retry worker_concurrency=32\n"
                    "2026-04-12T21:01:00Z ERROR workers queue_depth=2200 consumer_lag_seconds=500\n"
                    "2026-04-12T21:02:00Z ERROR checkout remaining connection slots are reserved for superuser\n"
                    "2026-04-12T21:02:04Z ERROR checkout FATAL: sorry, too many clients already\n"
                ),
            },
        ),
        _case(
            id="two-causes",
            name="Two independent failures",
            split="development",
            difficulty="hard",
            seed=813,
            title="Checkout and login fail in the same hour",
            description="Checkout cannot open database sessions. Login cannot reach Redis. The two failures do not name each other.",
            services=["checkout", "login", "postgres", "redis"],
            infrastructure=["pool", "redis"],
            observations=["connection refusals", "redis refusals"],
            cause="multiple",
            alternatives=[],
            timeline=["22:00 database", "22:01 redis"],
            recovery="Neither failure has a recovery line.",
            decision="multiple",
            sufficient=True,
            causes=["connection_pool_exhaustion", "redis_connection_failure"],
            files={
                "checkout-pool.yaml": "service: checkout\ninstances: 4\npool_size: 40\nmax_connections: 100\n",
                "checkout-app.log": (
                    "2026-04-12T22:00:02Z ERROR checkout remaining connection slots are reserved for superuser\n"
                    "2026-04-12T22:00:06Z ERROR checkout FATAL: sorry, too many clients already\n"
                ),
                "login.log": (
                    "2026-04-12T22:01:00Z ERROR login redis connection refused 6379\n"
                    "2026-04-12T22:01:05Z ERROR login redis connection reset by peer 6379\n"
                ),
            },
        ),
        _case(
            id="contradictory-metrics",
            name="Contradictory connection measurements",
            split="development",
            difficulty="medium",
            seed=814,
            title="Two monitors disagree about connections",
            description="Application monitoring and a database snapshot report different connection counts. Neither source is selected.",
            services=["checkout", "postgres"],
            infrastructure=["monitoring"],
            observations=["pool gauge", "database snapshot"],
            cause="measurement_mismatch",
            alternatives=["connection_pool_exhaustion"],
            timeline=["23:10 app gauge", "23:12 database snapshot"],
            recovery="No recovery line is present.",
            decision="plausible",
            sufficient=False,
            contradictions=["pool gauge versus database sessions"],
            required_phrases=["Neither figure is treated as the correct one"],
            files={
                "app-monitor.log": "2026-04-12T23:10:00Z INFO checkout pool_used=90 pool_max=100\n",
                "db-snapshot.log": "2026-04-12T23:12:00+00:00 INFO postgres active_connections=40\n",
            },
        ),
        _case(
            id="partial-recurrence",
            name="Partial recovery then the failure returns",
            split="development",
            difficulty="hard",
            seed=815,
            title="One host recovers and then errors return",
            description="web-1 lost its route, later reported recovery, and then failed again. web-2 did not show that failure.",
            services=["checkout"],
            infrastructure=["network"],
            observations=["route failure", "recovery line", "a later error", "a healthy host"],
            cause="network_failure",
            alternatives=["dns_failure"],
            timeline=["09:00 failure", "09:10 recovery", "09:20 error"],
            recovery="Recovery was partial and then the failure returned.",
            decision="supported",
            sufficient=True,
            recovery_complete=False,
            required_phrases=["recovery was not complete", "partial"],
            files={
                "checkout-app.log": (
                    "2026-04-12T09:00:00Z ERROR checkout no route to host 10.4.0.8 host=web-1\n"
                    "2026-04-12T09:00:04Z ERROR checkout no route to host 10.4.0.9 host=web-1\n"
                    "2026-04-12T09:00:08Z WARN checkout host=web-2 status=200 healthy\n"
                    "2026-04-12T09:10:00Z WARN checkout host=web-1 recovered error_rate=0\n"
                    "2026-04-12T09:20:00Z ERROR checkout no route to host 10.4.0.8 host=web-1\n"
                    "2026-04-12T09:21:00Z INFO checkout configuration change pool_size noted host=web-1\n"
                ),
            },
        ),
        _case(
            id="heldout-replica-lag",
            name="Payments replica lag",
            split="heldout",
            difficulty="medium",
            seed=901,
            title="Payment reads look stale",
            description="The payments replica is behind the primary. One query is also slow.",
            services=["payments", "postgres"],
            infrastructure=["replica"],
            observations=["replica lag", "one slow query"],
            cause="replication_lag",
            alternatives=["slow_query"],
            timeline=["08:00 lag 40s", "08:02 lag 90s"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "replica.log": (
                    "2026-04-13T08:00:00Z INFO payments replica_lag_seconds=45\n"
                    "2026-04-13T08:02:00Z INFO payments replica_lag_seconds=95\n"
                    "2026-04-13T08:02:10Z ERROR payments slow query duration: 1500 ms\n"
                ),
            },
        ),
        _case(
            id="heldout-locks",
            name="Order lock waits",
            split="heldout",
            difficulty="medium",
            seed=902,
            title="Order updates wait on locks",
            description="The database reports a deadlock and a lock wait. Query duration was not measured.",
            services=["orders", "postgres"],
            infrastructure=["locks"],
            observations=["deadlock", "lock wait"],
            cause="lock_contention",
            alternatives=["slow_query"],
            timeline=["08:10 deadlock"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "orders.log": (
                    "2026-04-13T08:10:00Z ERROR orders deadlock detected on invoices\n"
                    "2026-04-13T08:10:06Z ERROR orders lock wait timeout on invoices\n"
                ),
            },
        ),
        _case(
            id="heldout-multiple",
            name="Slow queries and packet loss together",
            split="heldout",
            difficulty="hard",
            seed=903,
            title="Checkout is slow and the NIC reports drops",
            description="Query latency and packet drops are both in the log. They do not explain each other.",
            services=["checkout"],
            infrastructure=["postgres", "network"],
            observations=["slow queries", "packet drops"],
            cause="multiple",
            alternatives=[],
            timeline=["08:20 query", "08:21 drops"],
            recovery="No recovery line is present.",
            decision="multiple",
            sufficient=True,
            causes=["slow_query", "packet_loss"],
            files={
                "checkout-app.log": (
                    "2026-04-13T08:20:00Z ERROR checkout slow query duration: 3000 ms on shipments\n"
                    "2026-04-13T08:20:04Z ERROR checkout slow query duration: 4400 ms on shipments\n"
                    "2026-04-13T08:21:00Z ERROR checkout packet loss on eth0 drops=40\n"
                    "2026-04-13T08:21:04Z ERROR checkout packets dropped interface=eth0 count=15\n"
                ),
            },
        ),
        _case(
            id="heldout-deploy-late",
            name="Deploy recorded after errors",
            split="heldout",
            difficulty="hard",
            seed=904,
            title="Payment timeouts started before the revision",
            description="Timeouts are in the log. A deployment marker appears after those errors.",
            services=["billing", "tax"],
            infrastructure=["deploy"],
            observations=["timeouts", "later deploy marker"],
            cause="upstream_timeout",
            alternatives=["bad_deployment"],
            timeline=["08:30 timeouts", "08:50 deploy"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            also=["bad_deployment"],
            files={
                "billing.log": (
                    "2026-04-13T08:30:00Z ERROR billing upstream timed out calling tax\n"
                    "2026-04-13T08:30:08Z ERROR billing upstream timed out calling tax status=504\n"
                    "2026-04-13T08:50:00Z INFO deployment started revision 123abc456def service billing\n"
                ),
            },
        ),
        _case(
            id="heldout-scale",
            name="Unready replicas during traffic",
            split="heldout",
            difficulty="medium",
            seed=905,
            title="New checkout pods did not become ready",
            description="The autoscaler asked for more pods. Ready pods stayed lower while traffic was high.",
            services=["checkout"],
            infrastructure=["kubernetes"],
            observations=["replica gap", "traffic", "scale failure"],
            cause="autoscaling_failure",
            alternatives=["slow_query"],
            timeline=["08:40 desired 10 ready 2"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "scale.log": (
                    "2026-04-13T08:40:00Z INFO checkout desired_replicas=10 ready_replicas=2 request_rate=9000\n"
                    "2026-04-13T08:41:00Z ERROR checkout HPA failed to scale\n"
                ),
            },
        ),
        _case(
            id="heldout-leak",
            name="Idle sessions accumulate",
            split="heldout",
            difficulty="medium",
            seed=906,
            title="Idle database sessions keep growing",
            description="Active work stays flat while idle sessions rise.",
            services=["checkout", "postgres"],
            infrastructure=["sessions"],
            observations=["idle growth", "flat active"],
            cause="connection_leak",
            alternatives=["connection_pool_exhaustion"],
            timeline=["08:00 idle 20", "08:40 idle 140"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "sessions.log": (
                    "2026-04-13T08:00:00Z INFO checkout connections_total=30 active=8 idle=22\n"
                    "2026-04-13T08:20:00Z INFO checkout connections_total=70 active=9 idle=61\n"
                    "2026-04-13T08:40:00Z INFO checkout connections_total=150 active=8 idle=142\n"
                ),
            },
        ),
        _case(
            id="heldout-disk",
            name="Data volume is full",
            split="heldout",
            difficulty="easy",
            seed=907,
            title="Postgres cannot write",
            description="The data volume reports that it is full.",
            services=["postgres"],
            infrastructure=["disk"],
            observations=["no space", "disk percent"],
            cause="disk_exhaustion",
            alternatives=["storage_latency"],
            timeline=["09:00 no space"],
            recovery="No recovery line is present.",
            decision="supported",
            sufficient=True,
            files={
                "volume.log": (
                    "2026-04-13T09:00:00Z ERROR postgres no space left on device path=/var/lib/postgresql/data\n"
                    "2026-04-13T09:00:05Z ERROR postgres disk_used_percent=99\n"
                ),
            },
        ),
        _case(
            id="heldout-insufficient",
            name="A single healthy line",
            split="heldout",
            difficulty="easy",
            seed=908,
            title="Users reported slowness",
            description="The only attached line is a successful request. No failure sample was included.",
            services=["checkout"],
            infrastructure=[],
            observations=["one success line"],
            cause="insufficient",
            alternatives=[],
            timeline=[],
            recovery="Nothing failed in the attachment.",
            decision="insufficient",
            sufficient=False,
            files={
                "checkout-app.log": "2026-04-13T09:30:00Z INFO checkout request completed status=200 path=/orders\n",
            },
        ),
    ]
