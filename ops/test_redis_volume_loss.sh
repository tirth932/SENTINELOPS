#!/bin/bash
# Deletes the Compose redisdata volume. Run this only when losing the local queue is acceptable.
# Postgres rows are not in Redis. After the volume is gone, startup recovery is what requeues recoverable work.
set -euo pipefail

echo "This removes the redisdata volume. Postgres is left in place."
docker compose stop redis
docker compose rm -f redis
docker volume rm sentinelops_redisdata || docker volume rm "$(basename "$(pwd)")_redisdata"
docker compose up -d redis
echo "REDIS_VOLUME_DELETED queue and counters in that volume are gone. Postgres run rows remain."
