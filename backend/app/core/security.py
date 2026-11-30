"""Password hashing (Argon2id), JWT session tokens and field-level encryption helpers."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AuthError, ServiceUnavailableError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: uuid.UUID, *, ttl_minutes: int | None = None) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes or settings.access_token_ttl_minutes)).timestamp()),
        "iss": "styleiq",
        "typ": "access",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> uuid.UUID:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm], issuer="styleiq",
                             options={"require": ["exp", "sub", "iss"]})
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AuthError("Invalid or expired session") from exc


def _fernet() -> Fernet:
    key = get_settings().body_data_encryption_key
    if not key:
        raise ServiceUnavailableError(
            "Body measurement storage is disabled: BODY_DATA_ENCRYPTION_KEY is not configured",
            code="encryption_not_configured")
    return Fernet(key.encode())


def encrypt_json(data: dict[str, Any]) -> bytes:
    return _fernet().encrypt(json.dumps(data).encode())


def decrypt_json(token: bytes) -> dict[str, Any]:
    try:
        return json.loads(_fernet().decrypt(token))
    except InvalidToken as exc:
        raise ServiceUnavailableError("Stored body measurements could not be decrypted") from exc
