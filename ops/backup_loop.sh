#!/bin/bash
# Scheduled backups for the Compose backup profile.
# BACKUP_INTERVAL_SECONDS is the recovery point objective target, not a guarantee.
set -euo pipefail

interval="${BACKUP_INTERVAL_SECONDS:-86400}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
while true; do
  if ! bash "$script_dir/backup_postgres.sh"; then
    echo "backup_failed" >&2
  fi
  sleep "$interval"
done
