from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.auth.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserPublicMe,
)
from app.api.v1.auth.services import authenticate_user, register_user
from app.api.v1.users.models import User
from app.core.security import create_access_token
from app.db.session import get_db
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register", response_model=UserPublicMe, status_code=status.HTTP_201_CREATED
)
def register(request: RegisterRequest, db: Session = Depends(get_db)) -> User:
    return register_user(db, request)


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = authenticate_user(db, request.email, request.password)
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserPublicMe)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
