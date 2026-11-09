from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, Location
from app.api.v1.users.models import User
from app.api.v1.users.schemas import (
    CategoryResponse,
    LocationResponse,
    UserProfileUpdate,
    UserResponse,
)
from app.db.session import get_db
from app.dependencies.auth import get_current_user

router = APIRouter(tags=["users"])


@router.get("/users/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/users/me", response_model=UserResponse)
def update_me(
    request: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    for field, value in request.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/categories", response_model=list[CategoryResponse])
def categories(db: Session = Depends(get_db)) -> list[Category]:
    return list(
        db.scalars(
            select(Category).where(Category.is_active.is_(True)).order_by(Category.name)
        )
    )


@router.get("/locations", response_model=list[LocationResponse])
def locations(db: Session = Depends(get_db)) -> list[Location]:
    return list(
        db.scalars(
            select(Location)
            .where(Location.is_active.is_(True))
            .order_by(Location.building, Location.area)
        )
    )
