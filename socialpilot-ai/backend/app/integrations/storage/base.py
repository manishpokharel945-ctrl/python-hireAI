"""Object storage abstract interface + local filesystem implementation."""

import os
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings

settings = get_settings()


class StorageBackend(ABC):
    """Abstract object storage interface (local in dev, S3-compatible in prod)."""

    @abstractmethod
    async def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        """Store bytes at `key` and return the stored key/path."""
        ...

    @abstractmethod
    async def read(self, key: str) -> bytes:
        """Read bytes for `key`."""
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete object at `key`."""
        ...


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage implementation for development."""

    def __init__(self, root_path: str | None = None):
        self.root = Path(root_path or settings.storage_local_path).resolve()

    def _resolve_safe_path(self, key: str) -> Path:
        target = (self.root / key.lstrip("/\\")).resolve()
        if not str(target).startswith(str(self.root)):
            raise ValueError("Invalid storage key: path traversal detected")
        return target

    async def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        target = self._resolve_safe_path(key)
        os.makedirs(target.parent, exist_ok=True)
        target.write_bytes(data)
        return key

    async def read(self, key: str) -> bytes:
        target = self._resolve_safe_path(key)
        return target.read_bytes()

    async def delete(self, key: str) -> None:
        target = self._resolve_safe_path(key)
        if target.exists():
            target.unlink()


def get_storage_backend() -> StorageBackend:
    """Return the configured storage backend."""
    return LocalStorageBackend()
