"""Shared FastAPI dependencies: DB session, current user, role checks."""

import uuid
from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.ratelimit import limiter
from app.core.security import decode_access_token
from app.modules.identity.models import Role, User

DbSession = Annotated[Session, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    db: DbSession,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if creds is None:
        raise _unauthorized("not authenticated")
    try:
        payload = decode_access_token(creds.credentials, get_settings())
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized("invalid or expired token") from None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("user not found or inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    """Dependency factory: allow only the given roles (RBAC)."""

    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="insufficient role")
        return user

    return checker


AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
OpsUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.STAFF))]


def ai_rate_limit(user: CurrentUser) -> None:
    """Per-user limit on endpoints that can call a language model (cost + abuse control)."""
    s = get_settings()
    if s.rate_limit_enabled:
        limiter("ai", s.ai_requests_per_minute).hit(str(user.id))
