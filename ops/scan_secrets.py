"""Fail when tracked files contain a private key or a live provider token.

Ignores example env files. A short literal such as a scrub prefix is not a token:
a match needs a private-key block, a gsk_ value of 20 or more characters, or an
AKIA key of 16 characters.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_KEY = "-----BEGIN "
TOKEN = re.compile(r"gsk_[A-Za-z0-9]{20,}")
AWS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff", ".woff2", ".ico"}


def tracked_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    paths: list[Path] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        text = raw.decode("utf-8")
        name = Path(text).name
        if name == ".env.example" or name == ".env" or name.endswith(".env.example"):
            continue
        paths.append(ROOT / text)
    return paths


def findings() -> list[str]:
    failed: list[str] = []
    for path in tracked_files():
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if PRIVATE_KEY in text and "PRIVATE KEY-----" in text:
            failed.append(f"{relative}: private key block")
        if TOKEN.search(text):
            failed.append(f"{relative}: live provider token")
        if AWS_KEY.search(text):
            failed.append(f"{relative}: cloud access key id")
    return failed


def main() -> int:
    failed = findings()
    if failed:
        print("\n".join(failed))
        return 1
    print("secret scan: no private keys or live provider tokens in tracked files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
