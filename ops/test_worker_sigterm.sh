#!/bin/bash
# Stop the worker with SIGTERM during an investigation, then check recovery.
set -euo pipefail

base="${API_URL:-http://localhost:8000}"
email="sigterm-$(date +%s)@example.com"
password="sigterm-pass-2026"
cookie="$(mktemp)"
mkdir -p backend/var
evidence="backend/var/sigterm-evidence.log"
trap 'rm -f "$cookie" "$evidence"' EXIT

python - "$evidence" <<'PY'
import sys
path = sys.argv[1]
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write("2026-04-12T10:00:00Z ERROR checkout upstream timed out after 30s\n")
    handle.write("2026-04-12T10:00:01Z ERROR checkout upstream timed out after 30s\n")
PY

registered="$(curl -fsS -c "$cookie" -b "$cookie" -H "content-type: application/json" \
  -d "{\"email\":\"$email\",\"name\":\"Sigterm Lab\",\"password\":\"$password\"}" \
  "$base/api/v1/auth/register")"
csrf="$(printf '%s' "$registered" | python -c 'import json,sys; print(json.load(sys.stdin)["csrf_token"])')"
incident="$(curl -fsS -c "$cookie" -b "$cookie" -H "x-csrf-token: $csrf" -H "content-type: application/json" \
  -d '{"title":"Checkout errors after a restart","description":"Checkout returned errors. The worker is being stopped on purpose.","severity":"medium"}' \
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
run_id="$(printf '%s' "$run" | python -c 'import json,sys; body=json.load(sys.stdin); print(body.get("run_id") or "")')"
# The hold keeps a picked-up run in "running" before any checkpoint. Stopping a
# still-queued run lets the next worker finish it instead of cancelling it.
if [ "${SENTINELOPS_WORKER_HOLD_SECONDS:-0}" != "0" ]; then
  held=""
  for _ in $(seq 1 60); do
    body="$(curl -fsS -c "$cookie" -b "$cookie" "$base/api/v1/incidents/$incident_id")"
    held="$(printf '%s' "$body" | python -c 'import json,sys; body=json.load(sys.stdin); print((body.get("run") or {}).get("status") or "")')"
    case "$held" in
      running) break ;;
      completed|failed|partially_completed|cancelled|root_cause_identified|needs_evidence|escalated|resolved)
        echo "SIGTERM_RECOVERY status=finished_before_stop observed=$held run_id=$run_id attachment=$attachment"
        exit 1
        ;;
    esac
    sleep 0.5
  done
  if [ "$held" != "running" ]; then
    echo "SIGTERM_RECOVERY status=not_running observed=$held run_id=$run_id attachment=$attachment"
    exit 1
  fi
fi
worker_id="$(docker compose ps -q worker)"
docker stop -t 20 "$worker_id"

open_tx="$(docker compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM pg_stat_activity WHERE state = 'idle in transaction';")"
open_tx="$(printf '%s' "$open_tx" | tr -d '[:space:]')"
test "$open_tx" = "0"

docker compose up -d worker
for _ in $(seq 1 40); do
  if curl -fsS "$base/api/v1/health" >/dev/null; then
    break
  fi
  sleep 1
done

for _ in $(seq 1 40); do
  body="$(curl -fsS -c "$cookie" -b "$cookie" "$base/api/v1/incidents/$incident_id")"
  status="$(printf '%s' "$body" | python -c 'import json,sys; body=json.load(sys.stdin); print((body.get("run") or {}).get("status") or "")')"
  case "$status" in
    completed|failed|partially_completed|cancelled|root_cause_identified|needs_evidence|escalated|resolved)
      error="$(docker compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT COALESCE(error, '') FROM agent_runs WHERE id = '${run_id}';" | tr -d '[:space:]')"
      echo "SIGTERM_RECOVERY status=$status error=$error run_id=$run_id attachment=$attachment open_transactions=$open_tx"
      if [ "${SENTINELOPS_WORKER_HOLD_SECONDS:-0}" != "0" ]; then
        test "$status" = "cancelled"
        test "$error" = "worker_interrupted"
      fi
      exit 0
      ;;
  esac
  sleep 3
done
echo "SIGTERM_RECOVERY status=timeout run_id=$run_id attachment=$attachment open_transactions=$open_tx"
exit 1
