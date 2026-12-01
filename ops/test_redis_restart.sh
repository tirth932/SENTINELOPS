#!/bin/bash
# Show that AOF keeps a key across a Redis process restart.
# Deleting the redisdata volume is a different test: queued jobs and counters are then gone.
set -euo pipefail

password="${REDIS_PASSWORD:-sentinelops-dev}"
docker compose exec -T redis redis-cli -a "$password" SET so:probe persisted
docker compose exec -T redis redis-cli -a "$password" SET so:queue marker
docker compose restart redis
for _ in $(seq 1 30); do
  if docker compose exec -T redis redis-cli -a "$password" PING | grep -q PONG; then
    break
  fi
  sleep 1
done
probe="$(docker compose exec -T redis redis-cli -a "$password" GET so:probe | tr -d '\r')"
queue="$(docker compose exec -T redis redis-cli -a "$password" GET so:queue | tr -d '\r')"
test "$probe" = "persisted"
test "$queue" = "marker"
echo "REDIS_RESTART_OK probe=$probe queue=$queue"
