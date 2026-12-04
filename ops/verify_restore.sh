#!/bin/bash
# Dump the source database, restore it into a separate database, and compare table counts.
set -euo pipefail

source_db="${PGDATABASE:?PGDATABASE is required}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
start="$(date +%s.%N)"
dump="$(bash "$script_dir/backup_postgres.sh" | tail -n 1)"
target="$(bash "$script_dir/restore_postgres.sh" "$dump")"
end="$(date +%s.%N)"
source_tables="$(psql -d "$source_db" -At -c "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")"
restore_tables="$(psql -d "$target" -At -c "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE';")"
if [[ "$source_tables" != "$restore_tables" ]]; then
  echo "table count mismatch source=${source_tables} restore=${restore_tables}" >&2
  exit 1
fi
echo "BACKUP_OK"
awk -v start="$start" -v end="$end" 'BEGIN { printf "RESTORE_SECONDS=%.3f\n", end - start }'
echo "SOURCE_TABLES=${source_tables}"
echo "RESTORE_TABLES=${restore_tables}"
echo "RESTORE_DATABASE=${target}"
