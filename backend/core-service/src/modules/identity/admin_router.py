from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import UUID4

from src.middleware.errors import ErrorResponse

from .dependencies import CurrentUser, require_roles
from .models import ApiClient, ApiClientCreate, ApiClientCreated, ApiKeyRevoke, Role, User, UserStatusUpdate

router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
    responses={status: {"model": ErrorResponse} for status in (401, 403)},
)


@router.get("/api-keys")
def list_api_keys(request: Request) -> list[ApiClient]:
    return request.app.state.api_client_repository.list()


@router.post("/api-keys", status_code=201, responses={422: {"model": ErrorResponse}})
def create_api_key(request: Request, payload: ApiClientCreate, admin: CurrentUser) -> ApiClientCreated:
    """Create an API key. The key itself appears only in this response and is stored hashed."""
    client, key = request.app.state.api_client_repository.create(
        name=payload.name, kind=payload.kind, scopes=payload.scopes, daily_quota=payload.daily_quota,
        actor_id=admin.id, reason=payload.reason,
    )
    return ApiClientCreated(**client.model_dump(), api_key=key)


@router.delete("/api-keys/{client_id}", responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
def revoke_api_key(
    request: Request, client_id: UUID4, payload: Annotated[ApiKeyRevoke, Body()], admin: CurrentUser
) -> ApiClient:
    """Revoke an API key. The record is kept for audit; the key stops working immediately."""
    client = request.app.state.api_client_repository.revoke(client_id, actor_id=admin.id, reason=payload.reason)
    if client is None:
        raise HTTPException(404, "Active API key not found.")
    return client


@router.patch(
    "/users/{user_id}/status",
    responses={status: {"model": ErrorResponse} for status in (404, 409, 422)},
)
def set_user_status(
    request: Request, user_id: UUID4, payload: UserStatusUpdate, admin: CurrentUser
) -> User:
    """Block or reactivate an account. Blocking signs the account out everywhere."""
    if user_id == admin.id:
        raise HTTPException(409, "You cannot change the status of your own account.")
    user = request.app.state.user_repository.set_active(
        user_id, payload.status == "active", actor_id=admin.id, reason=payload.reason
    )
    if user is None:
        raise HTTPException(404, "User not found.")
    return user
