"""FastAPI dependencies: database session, current user, CSRF guard and rate limits."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AuthError, ForbiddenError
from app.core.rate_limit import get_rate_limiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User

# Request-scoped DB session that commits BEFORE the response is sent (see app.database.session.get_db).
DbSession = Annotated[Session, Depends(get_db, scope="function")]

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-StyleIQ-Client"


def _extract_token(request: Request) -> tuple[str | None, bool]:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip(), False
    cookie = request.cookies.get(get_settings().session_cookie_name)
    return cookie, True


def get_current_user(request: Request, db: DbSession) -> User:
    token, from_cookie = _extract_token(request)
    if not token:
        raise AuthError("Authentication required")
    # Cookie sessions must carry a custom header on state-changing requests. Browsers cannot attach custom
    # headers cross-site without a CORS preflight, which our CORS policy only allows for the web origin.
    if from_cookie and request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "web":
        raise ForbiddenError("Missing CSRF header", code="csrf_failed")
    user_id = decode_access_token(token)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthError("Account not found or disabled")
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def rate_limit(scope: str, limit_attr: str, window_seconds: int) -> Callable[..., None]:
    """Per-client-IP limit for unauthenticated endpoints (login/register)."""

    def _dependency(request: Request) -> None:
        limit = int(getattr(get_settings(), limit_attr))
        ident = request.client.host if request.client else "unknown"
        get_rate_limiter().hit(f"{scope}:{ident}", limit, window_seconds)

    return _dependency


def user_rate_limit(scope: str, limit_attr: str, window_seconds: int) -> Callable[..., None]:
    """Per-user limit for authenticated endpoints (resolves the user first)."""

    def _dependency(user: CurrentUser) -> None:
        limit = int(getattr(get_settings(), limit_attr))
        get_rate_limiter().hit(f"{scope}:{user.id}", limit, window_seconds)

    return _dependency
