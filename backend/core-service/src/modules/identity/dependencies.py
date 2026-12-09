from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from jwt import InvalidTokenError

from .models import Role, User

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/auth/token", scheme_name="RuasOAuth2", auto_error=False
)


def unauthorized(message: str = "A valid access token is required.") -> HTTPException:
    return HTTPException(401, message, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(request: Request, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    if not token:
        raise unauthorized()
    try:
        user_id = request.app.state.identity_security.subject(token)
    except (InvalidTokenError, ValueError):
        raise unauthorized() from None

    user = request.app.state.user_repository.find_user(user_id)
    if user is None or not user.is_active:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_optional_user(request: Request, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User | None:
    """The caller when a token is sent, None for anonymous calls. A token that is sent but
    invalid is still rejected, so clients notice an expired session."""
    if not token:
        return None
    return get_current_user(request, token)


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def require_roles(*roles: Role, message: str = "Your role does not permit this action.") -> Callable[[User], None]:
    def authorize(user: CurrentUser) -> None:
        if user.role not in roles:
            raise HTTPException(403, message)

    return authorize


ADMIN_MODERATES_ONLY = "Admin accounts are for moderation only. Use a user account for this feature."
USER_ONLY = Depends(require_roles(Role.USER, message=ADMIN_MODERATES_ONLY))
"""For user features (reporting, confirming, Plus, saved routes, running). ADMIN accounts only
moderate: they never add evidence they may later judge, and never subscribe."""
