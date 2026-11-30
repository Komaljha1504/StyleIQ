from __future__ import annotations

import logging
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AuthError, ConflictError, ValidationAppError
from app.core.security import hash_password, verify_password
from app.integrations.auth_providers import get_auth_provider
from app.integrations.storage import get_storage
from app.models import ClothingImage, User, UserProfile

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("timing-equaliser-not-a-real-password-1")


def _normalise_email(email: str) -> str:
    return email.strip().lower()


def register(db: Session, email: str, password: str, display_name: str) -> User:
    email = _normalise_email(email)
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise ConflictError("An account with this email already exists")
    identity = get_auth_provider().register(email, password)
    user = User(email=email, display_name=display_name, auth_provider=identity.provider,
                external_id=identity.external_id,
                password_hash=hash_password(password) if identity.provider == "local" else None)
    user.profile = UserProfile()
    db.add(user)
    db.flush()
    logger.info("User registered", extra={"user_id": str(user.id)})
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    email = _normalise_email(email)
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    provider = get_auth_provider()
    if provider.name == "local":
        # Verify against a dummy hash when the user does not exist to keep timing uniform.
        hashed = user.password_hash if user and user.password_hash else _dummy_hash()
        if not verify_password(password, hashed) or user is None or not user.is_active:
            raise AuthError("Incorrect email or password")
    else:
        identity = provider.authenticate(email, password)
        if user is None:
            user = User(email=email, display_name=email.split("@")[0], auth_provider=identity.provider,
                        external_id=identity.external_id)
            user.profile = UserProfile()
            db.add(user)
    user.last_login_at = datetime.now(UTC)
    db.flush()
    return user


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if user.auth_provider != "local" or not user.password_hash:
        raise ValidationAppError("Password changes for this account are managed by the identity provider")
    if not verify_password(current, user.password_hash):
        raise AuthError("Current password is incorrect")
    user.password_hash = hash_password(new)


def delete_account(db: Session, user: User) -> None:
    """Hard-delete the account: rows cascade via foreign keys; image objects are removed from storage."""
    keys = db.scalars(select(ClothingImage.storage_key).where(ClothingImage.user_id == user.id)).all()
    db.delete(user)
    db.flush()
    storage = get_storage()
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            logger.exception("Failed to delete stored image %s", key)
