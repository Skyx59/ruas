import sqlite3
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from src.middleware.client_ip import client_ip
from src.middleware.errors import ErrorResponse

from .constants import ACCESS_TOKEN_TTL_SECONDS
from .dependencies import CurrentUser, unauthorized
from .identifiers import login_key
from .models import PasswordChange, ProfileUpdate, RefreshRequest, RegisterRequest, Role, TokenPair, User, UserProfile
from .security import PASSWORD_HASHER
from .tokens import IssuedToken, Rotation

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _token_pair(request: Request, user_id: UUID, issued: IssuedToken) -> TokenPair:
    remaining = (issued.expires_at - datetime.now(UTC)).total_seconds()
    return TokenPair(
        access_token=request.app.state.identity_security.issue_access(user_id),
        expires_in=ACCESS_TOKEN_TTL_SECONDS,
        refresh_token=issued.token,
        refresh_expires_in=max(0, int(remaining)),
    )


@router.post(
    "/register",
    status_code=201,
    responses={status: {"model": ErrorResponse} for status in (409, 422, 429)},
)
def register(request: Request, payload: RegisterRequest) -> User:
    state = request.app.state
    # Every attempt, including one for a taken email, spends the per-IP budget, so the
    # endpoint cannot be used to test many emails quickly.
    with state.register_limiter.attempt(client_ip(request)):
        if state.user_repository.email_exists(payload.email):
            raise HTTPException(409, "Email is already registered.")
        password_hash = PASSWORD_HASHER.hash(payload.password)
    try:
        # New accounts have no separate username; the normalized email fills that column.
        return state.user_repository.create(
            payload.email, password_hash, Role.USER, email=payload.email, display_name=payload.display_name
        )
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise HTTPException(409, "Email is already registered.") from None


@router.post(
    "/token",
    responses={status: {"model": ErrorResponse} for status in (401, 422, 429)},
)
def login(
    request: Request,
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> TokenPair:
    """Log in with an email (or the username of an account created before emails)."""
    state = request.app.state
    credentials = state.user_repository.find_credentials(form.username)
    # One budget per account however it is addressed (username or email); unknown
    # identifiers are budgeted by the value the lookup used.
    budget_key = f"user:{credentials['id']}" if credentials is not None else login_key(form.username)
    with state.login_limiter.attempt(client_ip(request), budget_key):
        password_ok = state.identity_security.check_password(
            form.password, credentials["password_hash"] if credentials is not None else None
        )
        if credentials is None or not credentials["is_active"] or not password_ok:
            raise unauthorized("Invalid email or password.")
    user_id = UUID(credentials["id"])
    issued = state.refresh_token_repository.issue(user_id)
    if issued is None:  # blocked while the password was being checked
        raise unauthorized("Invalid email or password.")
    _no_store(response)
    return _token_pair(request, user_id, issued)


@router.post("/refresh", responses={status: {"model": ErrorResponse} for status in (401, 422)})
def refresh(request: Request, response: Response, payload: RefreshRequest) -> TokenPair:
    """Exchange a refresh token for a new access token and a new refresh token.

    Each refresh token works once. Presenting one that was already used revokes every refresh
    token of the account, so all its sessions must log in again. The new refresh token keeps
    the session's expiry: 30 days after the login that started it.
    """
    result = request.app.state.refresh_token_repository.rotate(payload.refresh_token)
    if result.outcome is Rotation.REUSED:
        raise unauthorized("Refresh token was already used. All sessions were signed out.")
    if result.outcome is not Rotation.ROTATED:
        raise unauthorized("Invalid or expired refresh token.")
    _no_store(response)
    return _token_pair(request, result.user_id, result.issued)


@router.post("/logout", status_code=204, responses={422: {"model": ErrorResponse}})
def logout(request: Request, payload: RefreshRequest) -> Response:
    """Revoke a refresh token. Always 204, so the response reveals nothing about the token."""
    request.app.state.refresh_token_repository.revoke(payload.refresh_token)
    return Response(status_code=204)


@router.get("/me", responses={401: {"model": ErrorResponse}})
def me(user: CurrentUser) -> User:
    return user


@router.patch("/me", responses={status: {"model": ErrorResponse} for status in (401, 422)})
def update_me(request: Request, payload: ProfileUpdate, user: CurrentUser) -> User:
    """Change the account's display name. Only the owner and ADMINs ever see it."""
    updated = request.app.state.user_repository.set_display_name(user.id, payload.display_name)
    if updated is None:
        raise unauthorized("Account no longer exists.")
    return updated


@router.post("/me/password", status_code=204, responses={status: {"model": ErrorResponse} for status in (401, 403, 422, 429)})
def change_password(request: Request, payload: PasswordChange, user: CurrentUser) -> Response:
    """Change the password with the current one. Every refresh token of the account is revoked,
    so all devices (this one included) must log in again with the new password. Access tokens
    already issued stay valid until they expire (at most 30 minutes).

    Attempts share the login budget of the account, so the current password cannot be guessed
    faster here than on the login endpoint."""
    state = request.app.state
    with state.login_limiter.attempt(client_ip(request), f"user:{user.id}"):
        current = state.user_repository.password_hash_for(user.id)
        if not state.identity_security.check_password(payload.current_password, current):
            # 403, not 401: the access token is fine, so clients must not treat this as an expired session.
            raise HTTPException(403, "The current password is incorrect.")
        new_hash = PASSWORD_HASHER.hash(payload.new_password)
    if state.user_repository.set_password(user.id, new_hash) is None:
        raise unauthorized("Account no longer exists.")
    return Response(status_code=204)


@router.get("/me/profile", responses={401: {"model": ErrorResponse}})
def profile(request: Request, user: CurrentUser) -> UserProfile:
    state = request.app.state
    return UserProfile(
        account=user,
        statistics=state.road_conditions.statistics_for(user.id),
        contributor=state.standing_provider.standing_for(user.id),
        plan=state.plan_provider.plan_for(user.id),
    )
