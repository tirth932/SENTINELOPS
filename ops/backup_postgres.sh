#!/bin/bash
# Dump Postgres to BACKUP_DIR, which must not be the database data directory.
# Writes a custom-format dump and a sha256 sidecar. Mode 0600.
set -euo pipefail

: "${PGHOST:?PGHOST is required}"
: "${PGUSER:?PGUSER is required}"
: "${PGDATABASE:?PGDATABASE is required}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="${BACKUP_DIR}/${PGDATABASE}_${stamp}.dump"
pg_dump --format=custom --no-owner --file="$target" "$PGDATABASE"
chmod 600 "$target"
sha256sum "$target" > "${target}.sha256"
chmod 600 "${target}.sha256"

if [ -n "${BACKUP_COPY_DIR:-}" ]; then
  mkdir -p "$BACKUP_COPY_DIR"
  chmod 700 "$BACKUP_COPY_DIR"
  cp "$target" "${target}.sha256" "$BACKUP_COPY_DIR/"
  chmod 600 "$BACKUP_COPY_DIR/$(basename "$target")" "$BACKUP_COPY_DIR/$(basename "${target}.sha256")"
fi

find "$BACKUP_DIR" -type f -name '*.dump' -mtime +"$RETENTION_DAYS" -print0 | while IFS= read -r -d '' old; do
  rm -f "$old" "${old}.sha256"
done >/dev/null

echo "$target"
