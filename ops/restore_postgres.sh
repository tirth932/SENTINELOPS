#!/bin/bash
# Restore a dump into a new database. Never overwrites PGDATABASE.
# Usage: restore_postgres.sh /backups/file.dump [target_database]
set -euo pipefail

dump="${1:?dump path is required}"
source_db="${PGDATABASE:?PGDATABASE is required}"
target_db="${2:-${RESTORE_DATABASE:-sentinelops_restore}}"

if [[ "$target_db" == "$source_db" ]]; then
  echo "Refusing to restore over the source database ${source_db}." >&2
  exit 1
fi
if [[ ! "$target_db" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]]; then
  echo "Unsafe restore database name." >&2
  exit 1
fi

sha256sum --check --status "${dump}.sha256"
psql -d postgres -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${target_db}' AND pid <> pg_backend_pid();" >/dev/null
psql -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ${target_db};" >/dev/null
psql -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${target_db};" >/dev/null
pg_restore --no-owner --dbname="$target_db" "$dump" >/dev/null
psql -d "$target_db" -v ON_ERROR_STOP=1 -c "SELECT 1;" >/dev/null
echo "$target_db"
