#!/bin/bash
# Copy a dump to a second directory on this host, then restore that copy.
# The copy is not a separate disk and it is not remote storage.
set -euo pipefail
export MSYS_NO_PATHCONV=1
compose() { command docker compose -f docker-compose.yml -f docker-compose.dev.yml "$@"; }

copy_root="${BACKUP_COPY_DIR:-/tmp/sentinelops-backup-copy}"
dump_root="${BACKUP_DIR:-/tmp/sentinelops-backup}"
start="$(date +%s)"
compose exec -T \
  -e PGHOST=127.0.0.1 \
  -e PGUSER=sentinel \
  -e PGPASSWORD=sentinel \
  -e PGDATABASE=sentinelops \
  -e BACKUP_DIR="$dump_root" \
  -e BACKUP_COPY_DIR="$copy_root" \
  postgres bash -s < ops/backup_postgres.sh > backend/var/backup-path.txt
copy_seconds="$(( $(date +%s) - start ))"
dump="$(tr -d '\r' < backend/var/backup-path.txt | tail -n 1)"
name="$(basename "$dump")"

compose exec -T postgres bash -lc "set -euo pipefail
dump='$dump'
copy='$copy_root/$name'
test -f \"\$copy\"
test ! -L \"\$copy\"
test \"\$(readlink -f \"\$dump\")\" != \"\$(readlink -f \"\$copy\")\"
expected=\$(awk '{print \$1}' \"\${copy}.sha256\")
actual=\$(sha256sum \"\$copy\" | awk '{print \$1}')
test \"\$expected\" = \"\$actual\"
sidecar=\$(awk '{print \$1}' \"\${dump}.sha256\")
test \"\$sidecar\" = \"\$actual\"
echo \"\$actual\"
"

restore_start="$(date +%s)"
compose exec -T \
  -e PGHOST=127.0.0.1 \
  -e PGUSER=sentinel \
  -e PGPASSWORD=sentinel \
  -e PGDATABASE=sentinelops \
  postgres bash -s -- "$copy_root/$name" sentinelops_restore < ops/restore_postgres.sh
restore_seconds="$(( $(date +%s) - restore_start ))"

source_tables="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';" | tr -d '[:space:]')"
restore_tables="$(compose exec -T postgres psql -U sentinel -d sentinelops_restore -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public';" | tr -d '[:space:]')"
source_runs="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT count(*) FROM agent_runs;" | tr -d '[:space:]')"
restore_runs="$(compose exec -T postgres psql -U sentinel -d sentinelops_restore -tAc "SELECT count(*) FROM agent_runs;" | tr -d '[:space:]')"
source_ok="$(compose exec -T postgres psql -U sentinel -d sentinelops -tAc "SELECT 1;" | tr -d '[:space:]')"

python - "$source_tables" "$restore_tables" "$source_runs" "$restore_runs" "$copy_seconds" "$restore_seconds" "$dump_root" "$copy_root" "$source_ok" <<'PY'
import json, sys
source_tables, restore_tables, source_runs, restore_runs, copy_seconds, restore_seconds, dump_root, copy_root, source_ok = sys.argv[1:]
same = source_tables == restore_tables and source_runs == restore_runs and source_ok == "1"
print(json.dumps({
    "destination": "another directory on the same host",
    "separate_disk": False,
    "remote_storage": False,
    "dump_dir": dump_root,
    "copy_dir": copy_root,
    "copy_seconds": int(copy_seconds),
    "restore_seconds": int(restore_seconds),
    "source_database": "sentinelops",
    "restore_database": "sentinelops_restore",
    "source_left_in_place": source_ok == "1",
    "public_tables": {"source": int(source_tables), "restore": int(restore_tables)},
    "agent_runs": {"source": int(source_runs), "restore": int(restore_runs)},
    "outcome": "pass" if same else "fail",
}, indent=2))
raise SystemExit(0 if same else 1)
PY
