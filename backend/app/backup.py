"""Upload a checked dump to S3-compatible storage and download it back.

A failed upload deletes only its partial object. The previous dump is left in place.
Restore verification writes a new file. It does not open the primary database.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.config import get_settings
from app.s3 import S3Client, S3Error


def backup_client() -> S3Client:
    settings = get_settings()
    if not settings.backup_s3_bucket.strip():
        raise RuntimeError("BACKUP_S3_BUCKET is empty.")
    return S3Client(
        endpoint=settings.backup_s3_endpoint,
        bucket=settings.backup_s3_bucket,
        access_key=settings.backup_s3_access_key_id,
        secret_key=settings.backup_s3_secret_access_key,
        region=settings.backup_s3_region,
        sse=settings.backup_s3_sse,
    )


def assert_safe_target(target: str, source: str) -> None:
    if not target or target == source:
        raise ValueError("Refusing to restore over the primary database.")
    if not target[0].isalpha() or not target.replace("_", "").isalnum():
        raise ValueError("Unsafe restore database name.")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stamp(key: str) -> datetime | None:
    name = Path(key).name
    if "_" not in name or not name.endswith(".dump"):
        return None
    raw = name.split("_", 1)[1][: -len(".dump")]
    try:
        return datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None


def apply_retention(client: S3Client, keep: str) -> list[str]:
    """Delete dumps older than the retention window. Never delete `keep` or the last dump."""

    settings = get_settings()
    dumps = [item for item in client.list_keys("postgres/") if item.endswith(".dump")]
    if len(dumps) <= 1:
        return []
    cutoff = datetime.now(UTC) - timedelta(days=settings.backup_retention_days)
    removed: list[str] = []
    for item in dumps:
        if item == keep:
            continue
        stamp = _stamp(item)
        if stamp is not None and stamp < cutoff:
            client.delete(item)
            client.delete(item + ".sha256")
            client.delete(item + ".metadata.json")
            removed.append(item)
    if keep in removed:
        raise RuntimeError("Retention removed the backup that just succeeded.")
    return removed


def upload_dump(path: Path, revision: str = "") -> dict:
    settings = get_settings()
    digest = sha256_file(path)
    sidecar = Path(str(path) + ".sha256")
    if sidecar.is_file():
        recorded = sidecar.read_text(encoding="utf-8").strip().split()[0]
        if recorded != digest:
            raise RuntimeError("Local checksum does not match the dump.")
    key = f"postgres/{path.name}"
    partial = key + ".partial"
    data = path.read_bytes()
    client = backup_client()
    try:
        client.ensure_bucket()
        client.put(partial, data)
        if client.head(partial) != len(data):
            raise RuntimeError("Partial upload size did not match.")
        client.copy(partial, key)
        remote = hashlib.sha256(client.get(key)).hexdigest()
        if remote != digest:
            client.delete(key)
            raise RuntimeError("Uploaded object checksum did not match.")
        client.put(key + ".sha256", (digest + "\n").encode("utf-8"))
        metadata = {
            "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "application_version": settings.app_version,
            "git_sha": settings.git_sha,
            "alembic_revision": revision,
            "sha256": digest,
            "format": "pg_dump_custom",
        }
        client.put(key + ".metadata.json", json.dumps(metadata).encode("utf-8"))
        confirmed = client.get(key + ".sha256").decode("utf-8").strip().split()[0]
        if confirmed != digest:
            raise RuntimeError("Checksum object did not match.")
        removed = apply_retention(client, keep=key)
        client.delete(partial)
        return {"key": key, "sha256": digest, "removed": removed, "metadata": metadata}
    except Exception:
        try:
            client.delete(partial)
        except S3Error:
            pass
        raise
    finally:
        client.close()


def download_verified(key: str, dest: Path) -> dict:
    if key.endswith(".partial") or not key.endswith(".dump"):
        raise ValueError("Refusing a partial or non-dump object.")
    client = backup_client()
    try:
        data = client.get(key)
        checksum = client.get(key + ".sha256").decode("utf-8").strip().split()[0]
        digest = hashlib.sha256(data).hexdigest()
        if digest != checksum:
            raise RuntimeError("Downloaded checksum did not match.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        temporary = dest.with_name(dest.name + ".partial")
        temporary.write_bytes(data)
        temporary.replace(dest)
        dest.with_name(dest.name + ".sha256").write_text(digest + "\n", encoding="utf-8")
        metadata: dict = {}
        try:
            metadata = json.loads(client.get(key + ".metadata.json").decode("utf-8"))
        except S3Error:
            metadata = {}
        return {"key": key, "sha256": digest, "path": str(dest), "metadata": metadata}
    finally:
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upload or download a verified Postgres dump.")
    sub = parser.add_subparsers(dest="command", required=True)
    upload = sub.add_parser("upload")
    upload.add_argument("dump")
    upload.add_argument("--revision", default="")
    restore = sub.add_parser("restore")
    restore.add_argument("--key", required=True)
    restore.add_argument("--dest", required=True)
    restore.add_argument("--target", default="sentinelops_restore")
    args = parser.parse_args(argv)
    if args.command == "upload":
        print(json.dumps(upload_dump(Path(args.dump), args.revision)))
        return 0
    assert_safe_target(args.target, os.environ.get("PGDATABASE", "sentinelops"))
    print(json.dumps(download_verified(args.key, Path(args.dest))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
