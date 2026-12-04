#!/bin/sh
# The image starts as root only long enough to make the upload directory writable.
set -eu
mkdir -p "${UPLOAD_DIR:-/data/uploads}"
chown -R sentinel:sentinel "${UPLOAD_DIR:-/data/uploads}"

# Hosts such as Render inject PORT. Rewrite it only for the API command.
# The ARQ worker command does not start with uvicorn, so it is left unchanged.
if [ "${1:-}" = "uvicorn" ] && [ -n "${PORT:-}" ]; then
  exec python - "$@" <<'PY'
import os
import sys

port = os.environ["PORT"]
args = sys.argv[1:]
rewritten: list[str] = ["runuser", "-u", "sentinel", "--"]
index = 0
replaced = False
while index < len(args):
    arg = args[index]
    if arg == "--port" and index + 1 < len(args):
        rewritten.extend(["--port", port])
        index += 2
        replaced = True
        continue
    if arg.startswith("--port="):
        rewritten.append("--port=" + port)
        index += 1
        replaced = True
        continue
    rewritten.append(arg)
    index += 1
if not replaced:
    rewritten.extend(["--port", port])
os.execvp(rewritten[0], rewritten)
PY
fi

exec runuser -u sentinel -- "$@"
