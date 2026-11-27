"""Object storage. Bytes never go into Postgres."""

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
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def _path(self, key: str) -> Path:
        cleaned = Path(key)
        if cleaned.is_absolute() or ".." in cleaned.parts:
            raise ValueError("Unsafe object key.")
        return self.root / cleaned


def get_storage() -> LocalStorage:
    return LocalStorage(get_settings().upload_dir)
