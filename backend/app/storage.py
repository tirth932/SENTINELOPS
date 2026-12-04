"""Object storage. Bytes never go into Postgres.

Files survive an API restart only when UPLOAD_DIR is a persistent directory,
such as the Compose bind mount. An ephemeral container filesystem is not durable.
"""

from __future__ import annotations

from pathlib import Path

from app.config import Settings, get_settings
from app.s3 import S3Client


def reject_unsafe_key(key: str) -> None:
    if not key or key.startswith(("/", "\\")) or Path(key).anchor or Path(key).is_absolute() or ".." in Path(key).parts:
        raise ValueError("Unsafe object key.")


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".partial")
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def stat(self, key: str) -> dict[str, str | int]:
        path = self._path(key)
        return {
            "content_length": path.stat().st_size,
            "content_type": "",
            "etag": "",
            "checksum_sha256": "",
        }

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def _path(self, key: str) -> Path:
        reject_unsafe_key(key)
        root = self.root.resolve()
        path = (root / key).resolve()
        if path != root and root not in path.parents:
            raise ValueError("Unsafe object key.")
        return path


class S3Storage:
    """Same key rules as local storage. Existing local files are not moved."""

    def __init__(self, settings: Settings) -> None:
        self._client = S3Client(
            endpoint=settings.storage_s3_endpoint,
            bucket=settings.storage_s3_bucket,
            access_key=settings.storage_s3_access_key_id,
            secret_key=settings.storage_s3_secret_access_key,
            region=settings.storage_s3_region,
        )

    def put(self, key: str, data: bytes) -> None:
        reject_unsafe_key(key)
        partial = key + ".partial"
        try:
            self._client.put(partial, data)
            self._client.copy(partial, key)
        except Exception:
            self._client.delete(partial)
            raise
        self._client.delete(partial)

    def get(self, key: str) -> bytes:
        reject_unsafe_key(key)
        return self._client.get(key)

    def exists(self, key: str) -> bool:
        reject_unsafe_key(key)
        return self._client.exists(key)

    def stat(self, key: str) -> dict[str, str | int]:
        reject_unsafe_key(key)
        return self._client.stat(key)

    def presign_put(self, key: str, content_type: str, content_length: int) -> tuple[str, dict[str, str]]:
        reject_unsafe_key(key)
        return self._client.presign_put(key, content_type, content_length)

    def delete(self, key: str) -> None:
        reject_unsafe_key(key)
        self._client.delete(key)


def directory_writable(root: str) -> bool:
    try:
        path = Path(root)
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".ready-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def storage_available() -> bool:
    settings = get_settings()
    if settings.storage_backend == "s3":
        client = S3Client(
            endpoint=settings.storage_s3_endpoint,
            bucket=settings.storage_s3_bucket,
            access_key=settings.storage_s3_access_key_id,
            secret_key=settings.storage_s3_secret_access_key,
            region=settings.storage_s3_region,
        )
        try:
            client.head_bucket()
            return True
        except Exception:
            return False
        finally:
            client.close()
    return directory_writable(settings.upload_dir)


def get_storage() -> LocalStorage | S3Storage:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return LocalStorage(settings.upload_dir)
