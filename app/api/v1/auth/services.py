from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth.schemas import RegisterRequest
from app.api.v1.users.models import User, UserRole
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import hash_password, verify_password


def register_user(db: Session, request: RegisterRequest) -> User:
    if db.scalar(select(User).where(User.email == request.email)):
        raise ConflictError("An account with this email already exists")
    user = User(
        name=request.name,
        email=request.email,
        student_id=request.student_id,
        password_hash=hash_password(request.password),
        role=UserRole.USER,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or not verify_password(password, user.password_hash)
        or user.account_status.value == "SUSPENDED"
    ):
        raise UnauthorizedError("Invalid credentials")
    return user
