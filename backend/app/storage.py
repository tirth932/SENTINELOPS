"""Object storage. Bytes never go into Postgres.

Files survive an API restart only when UPLOAD_DIR is a persistent directory,
such as the Compose bind mount. An ephemeral container filesystem is not durable.
"""

from __future__ import annotations

from pathlib import Path

from app.config import get_settings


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

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def _path(self, key: str) -> Path:
        cleaned = Path(key)
        if cleaned.is_absolute() or ".." in cleaned.parts:
            raise ValueError("Unsafe object key.")
        return self.root / cleaned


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


def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().upload_dir)
