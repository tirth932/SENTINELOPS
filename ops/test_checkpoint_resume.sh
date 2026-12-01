#!/bin/bash
# Resume one investigation after SIGTERM, once a LangGraph checkpoint exists.
set -euo pipefail
compose() { command docker compose -f docker-compose.yml -f docker-compose.dev.yml "$@"; }

base="${API_URL:-http://127.0.0.1:8000}"
email="checkpoint-$(date +%s)@example.com"
password="checkpoint-pass-2026"
mkdir -p backend/var
cookie="backend/var/checkpoint.cookies"
rm -f "$cookie"
evidence="backend/var/checkpoint-evidence.log"
trap 'rm -f "$cookie" "$evidence"' EXIT

python - "$evidence" <<'PY'
import sys
path = sys.argv[1]
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write("2026-04-12T10:00:00Z ERROR checkout upstream timed out after 30s\n")
    handle.write("2026-04-12T10:00:04Z ERROR checkout upstream timed out after 30s\n")
PY

export LLM_PROVIDER=deterministic
export SENTINELOPS_WORKER_HOLD_SECONDS=0
export SENTINELOPS_CHECKPOINT_HOLD_SECONDS=20
compose up -d --force-recreate --no-deps worker
for _ in $(seq 1 40); do
  if curl -fsS "$base/api/v1/health" >/dev/null; then
    break
  fi
  sleep 1
done

registered="$(curl -fsS -c "$cookie" -b "$cookie" -H "content-type: application/json" \
  -d "{\"email\":\"$email\",\"name\":\"Checkpoint Lab\",\"password\":\"$password\"}" \
  "$base/api/v1/auth/register")"
csrf="$(printf '%s' "$registered" | python -c 'import json,sys; print(json.load(sys.stdin)["csrf_token"])')"
incident="$(curl -fsS -c "$cookie" -b "$cookie" -H "x-csrf-token: $csrf" -H "content-type: application/json" \
  -d '{"title":"Checkout timeouts during a worker stop","description":"Checkout returned timeouts. The worker is stopped after a checkpoint.","severity":"medium"}' \
  "$base/api/v1/incidents")"
incident_id="$(printf '%s' "$incident" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
curl -fsS -c "$cookie" -b "$cookie" -H "x-csrf-token: $csrf" \
  -F "file=@${evidence};filename=checkout.log;type=text/plain" \
  "$base/api/v1/incidents/$incident_id/attachments" >/dev/null
for _ in $(seq 1 60); do
  body="$(curl -fsS -c "$cookie" -b "$cookie" "$base/api/v1/incidents/$incident_id")"
  attachment="$(printf '%s' "$body" | python -c 'import json,sys; body=json.load(sys.stdin); rows=body.get("attachments") or []; print(rows[0]["status"] if rows else "")')"
  case "$attachment" in
    ready|failed) break ;;
  esac
  sleep 1
done

run="$(curl -fsS -c "$cookie" -b "$cookie" -H "x-csrf-token: $csrf" -X POST \
  "$base/api/v1/incidents/$incident_id/investigations")"
run_id="$(printf '%s' "$run" | python -c 'import json,sys; print(json.load(sys.stdin)["run_id"])')"

pending="false"
status=""
for _ in $(seq 1 40); do
  status="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT status FROM agent_runs WHERE id = '${run_id}';" | tr -d '[:space:]')"
  pending="$(compose exec -T worker python -c 'import asyncio,json,sys
from app.services.runs import open_checkpointer
async def main():
    graph = await open_checkpointer()
    snapshot = await graph.aget_state({"configurable": {"thread_id": sys.argv[1]}})
    nxt = list(getattr(snapshot, "next", ()) or ())
    print("true" if nxt else "false")
asyncio.run(main())' "$run_id" 2>/dev/null | tr -d '[:space:]' || true)"
  if [ "$status" = "running" ] && [ "$pending" = "true" ]; then
    break
  fi
  echo "poll status=$status pending=$pending"
  sleep 1
done
test "$status" = "running"
test "$pending" = "true"

tables="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT string_agg(table_name, ',') FROM information_schema.tables WHERE table_schema = 'public' AND table_name LIKE '%checkpoint%';" | tr -d '[:space:]')"

docker stop -t 20 "$(compose ps -q worker)"
open_tx="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM pg_stat_activity WHERE state = 'idle in transaction';" | tr -d '[:space:]')"
test "$open_tx" = "0"

export SENTINELOPS_CHECKPOINT_HOLD_SECONDS=0
compose up -d --force-recreate --no-deps worker

final=""
for _ in $(seq 1 40); do
  body="$(curl -fsS -c "$cookie" -b "$cookie" "$base/api/v1/incidents/$incident_id")"
  final="$(printf '%s' "$body" | python -c 'import json,sys; print((json.load(sys.stdin).get("run") or {}).get("status") or "")')"
  case "$final" in
    completed|failed|partially_completed|cancelled|root_cause_identified|needs_evidence|escalated|resolved) break ;;
  esac
  sleep 2
done

recovery="$(compose logs --tail 120 worker 2>&1 | python -c 'import sys
text=sys.stdin.read()
line=next((item for item in reversed(text.splitlines()) if "runs_recovered" in item), "")
print(line)')"

runs="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM agent_runs WHERE incident_id = '${incident_id}';" | tr -d '[:space:]')"
reports="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM agent_runs WHERE incident_id = '${incident_id}' AND report IS NOT NULL AND report <> '{}'::jsonb;" | tr -d '[:space:]')"
dupes="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM (SELECT agent FROM agent_tasks WHERE run_id = '${run_id}' GROUP BY agent HAVING count(*) > 1) d;" | tr -d '[:space:]')"

python - "$final" "$run_id" "$incident_id" "$pending" "$open_tx" "$runs" "$reports" "$dupes" "$tables" "$recovery" <<'PY'
import json, sys
final, run_id, incident_id, pending, open_tx, runs, reports, dupes, tables, recovery = sys.argv[1:]
import re
resumed = bool(re.search(r"resumed[\"']?\s*[:=]\s*1\b", recovery))
ok = (
    pending == "true"
    and open_tx == "0"
    and runs == "1"
    and reports == "1"
    and dupes == "0"
    and resumed
    and final in {"root_cause_identified", "needs_evidence", "completed", "resolved", "escalated", "partially_completed"}
)
print(json.dumps({
    "run_id": run_id,
    "incident_id": incident_id,
    "checkpoint_pending_while_running": pending == "true",
    "checkpoint_tables": tables,
    "open_idle_transactions": int(open_tx or 0),
    "recovery_log": recovery,
    "resumed_once": resumed,
    "final_status": final,
    "agent_runs": int(runs or 0),
    "reports": int(reports or 0),
    "duplicated_specialist_tasks": int(dupes or 0),
    "outcome": "pass" if ok else "fail",
}, indent=2))
raise SystemExit(0 if ok else 1)
PY
