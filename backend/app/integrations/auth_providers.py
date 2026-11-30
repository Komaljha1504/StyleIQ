"""Authentication providers.

* ``LocalAuthProvider``  - Argon2id password hashes in PostgreSQL; StyleIQ issues its own JWT session.
* ``SupabaseAuthProvider`` - delegates credential checks to Supabase Auth (GoTrue REST API) and maps the
  Supabase user to a local ``users`` row. StyleIQ still issues its own session cookie so the rest of the
  API is provider-agnostic. Requires SUPABASE_URL and SUPABASE_ANON_KEY.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.errors import AuthError, ConflictError, ServiceUnavailableError


@dataclass(frozen=True)
class ExternalIdentity:
    provider: str
    external_id: str | None
    email: str


class AuthProvider(Protocol):
    name: str

    def register(self, email: str, password: str) -> ExternalIdentity: ...

    def authenticate(self, email: str, password: str) -> ExternalIdentity: ...


class LocalAuthProvider:
    """Credential verification for local accounts happens in AuthService against the users table."""

    name = "local"

    def register(self, email: str, password: str) -> ExternalIdentity:
        return ExternalIdentity("local", None, email)

    def authenticate(self, email: str, password: str) -> ExternalIdentity:
        return ExternalIdentity("local", None, email)


class SupabaseAuthProvider:
    name = "supabase"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.supabase_url or not settings.supabase_anon_key:
            raise ServiceUnavailableError("Supabase Auth is selected but SUPABASE_URL / SUPABASE_ANON_KEY are unset")
        self._base = settings.supabase_url.rstrip("/") + "/auth/v1"
        self._headers = {"apikey": settings.supabase_anon_key, "Content-Type": "application/json"}

    def _post(self, path: str, body: dict[str, str]) -> dict[str, object]:
        try:
            response = httpx.post(self._base + path, json=body, headers=self._headers, timeout=8.0)
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError("Supabase Auth is unreachable") from exc
        if response.status_code in (400, 401, 422):
            message = response.json().get("msg") or response.json().get("error_description") or "Invalid credentials"
            if "already" in str(message).lower():
                raise ConflictError("An account with this email already exists")
            raise AuthError(str(message))
        if response.status_code >= 300:
            raise ServiceUnavailableError(f"Supabase Auth error ({response.status_code})")
        return response.json()  # type: ignore[no-any-return]

    def register(self, email: str, password: str) -> ExternalIdentity:
        data = self._post("/signup", {"email": email, "password": password})
        user = data.get("user", data)
        user_id = user.get("id") if isinstance(user, dict) else None
        if not user_id:
            raise ServiceUnavailableError("Supabase did not return a user id")
        return ExternalIdentity("supabase", str(user_id), email)

    def authenticate(self, email: str, password: str) -> ExternalIdentity:
        data = self._post("/token?grant_type=password", {"email": email, "password": password})
        user = data.get("user")
        if not isinstance(user, dict) or not user.get("id"):
            raise AuthError("Invalid credentials")
        return ExternalIdentity("supabase", str(user["id"]), email)


def get_auth_provider() -> AuthProvider:
    return SupabaseAuthProvider() if get_settings().auth_provider == "supabase" else LocalAuthProvider()
