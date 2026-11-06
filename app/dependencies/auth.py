from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.users.models import AccountStatus, User, UserRole
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise UnauthorizedError("Authentication required")
    payload = decode_token(credentials.credentials)
    user = db.scalar(select(User).where(User.id == int(payload["sub"])))
    if user is None or user.account_status == AccountStatus.SUSPENDED:
        raise UnauthorizedError("Authentication required")
    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    payload = decode_token(credentials.credentials)
    user = db.scalar(select(User).where(User.id == int(payload["sub"])))
    if user is None or user.account_status == AccountStatus.SUSPENDED:
        return None
    return user


def require_role(*roles: UserRole) -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError("Insufficient permissions")
        return user

    return dependency


require_admin = require_role(UserRole.ADMIN)
require_staff = require_role(UserRole.MODERATOR, UserRole.ADMIN)
