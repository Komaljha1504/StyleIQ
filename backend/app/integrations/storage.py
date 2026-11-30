"""Object storage abstraction for wardrobe images.

Images are never served from a public bucket: the API streams them after an ownership check.
* ``LocalStorage``    - filesystem directory (default; zero-cost local development).
* ``SupabaseStorage`` - Supabase Storage REST API using the service-role key (server-side only).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.errors import NotFoundError, ServiceUnavailableError

_SAFE_KEY = re.compile(r"^[a-zA-Z0-9/_\-.]+$")


def _validate_key(key: str) -> str:
    if not _SAFE_KEY.match(key) or ".." in key or key.startswith("/"):
        raise ValueError(f"Unsafe storage key: {key!r}")
    return key


class StorageBackend(Protocol):
    name: str

    def put(self, key: str, data: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / _validate_key(key)).resolve()
        if self.root not in path.parents:
            raise ValueError("Storage key escapes root")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise NotFoundError("Image not found")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        path.unlink(missing_ok=True)


class SupabaseStorage:
    name = "supabase"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise ServiceUnavailableError("Supabase Storage selected but SUPABASE_URL / SERVICE_ROLE_KEY are unset")
        self._base = f"{settings.supabase_url.rstrip('/')}/storage/v1/object/{settings.supabase_storage_bucket}"
        self._headers = {"Authorization": f"Bearer {settings.supabase_service_role_key}",
                         "apikey": settings.supabase_service_role_key}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        headers = self._headers | {"Content-Type": content_type, "x-upsert": "true"}
        response = httpx.post(f"{self._base}/{_validate_key(key)}", content=data, headers=headers, timeout=20)
        if response.status_code >= 300:
            raise ServiceUnavailableError(f"Supabase Storage upload failed ({response.status_code})")

    def get(self, key: str) -> bytes:
        response = httpx.get(f"{self._base}/{_validate_key(key)}", headers=self._headers, timeout=20)
        if response.status_code == 404 or response.status_code == 400:
            raise NotFoundError("Image not found")
        if response.status_code >= 300:
            raise ServiceUnavailableError(f"Supabase Storage download failed ({response.status_code})")
        return response.content

    def delete(self, key: str) -> None:
        httpx.request("DELETE", self._base, headers=self._headers, json={"prefixes": [_validate_key(key)]},
                      timeout=20)


_storage: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage
    if _storage is None:
        settings = get_settings()
        _storage = SupabaseStorage() if settings.storage_backend == "supabase" else LocalStorage(
            settings.storage_local_root)
    return _storage


def reset_storage() -> None:
    global _storage
    _storage = None
