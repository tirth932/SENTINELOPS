#!/bin/sh
# The image starts as root only long enough to make the upload directory writable.
set -eu
mkdir -p "${UPLOAD_DIR:-/data/uploads}"
chown -R sentinel:sentinel "${UPLOAD_DIR:-/data/uploads}"
exec runuser -u sentinel -- "$@"
