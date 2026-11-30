from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession, rate_limit
from app.core.errors import ValidationAppError
from app.core.security import create_access_token
from app.models import User
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    UserOut,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
auth_limit = Depends(rate_limit("auth", "rate_limit_auth_per_minute", 60))


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        onboarding_completed=bool(user.profile and user.profile.onboarding_completed),
        auth_provider=user.auth_provider,
    )


def _issue(response: Response, user: User) -> AuthResponse:
    settings = get_settings()
    token = create_access_token(user.id)
    response.set_cookie(
        settings.session_cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.access_token_ttl_minutes * 60,
        path="/",
    )
    return AuthResponse(user=user_out(user), access_token=token)


@router.post("/register", response_model=AuthResponse, status_code=201, dependencies=[auth_limit])
def register(db: DbSession, body: RegisterRequest, response: Response) -> AuthResponse:
    user = auth_service.register(db, body.email, body.password, body.display_name)
    return _issue(response, user)


@router.post("/login", response_model=AuthResponse, dependencies=[auth_limit])
def login(db: DbSession, body: LoginRequest, response: Response) -> AuthResponse:
    user = auth_service.authenticate(db, body.email, body.password)
    return _issue(response, user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> Response:
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return user_out(user)


@router.post("/change-password", status_code=204)
def change_password(user: CurrentUser, db: DbSession, body: ChangePasswordRequest) -> Response:
    auth_service.change_password(db, user, body.current_password, body.new_password)
    return Response(status_code=204)


@router.delete("/account", status_code=204)
def delete_account(user: CurrentUser, db: DbSession, body: DeleteAccountRequest, response: Response) -> Response:
    if body.confirm != "DELETE":
        raise ValidationAppError('Type "DELETE" to confirm account deletion')
    auth_service.delete_account(db, user)
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    response.status_code = 204
    return response
