from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.notifications.models import Notification
from app.api.v1.notifications.schemas import (
    NotificationListResponse,
    NotificationResponse,
    ReadAllResponse,
)
from app.api.v1.notifications.services import (
    list_notifications,
    mark_all_read,
    mark_read,
)
from app.api.v1.users.models import User
from app.db.session import get_db
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
def list_mine(
    unread_only: bool = False,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    items, total, unread_count = list_notifications(
        db, current_user, unread_only=unread_only, limit=limit, offset=offset
    )
    return {
        "items": items,
        "total": total,
        "unread_count": unread_count,
        "limit": limit,
        "offset": offset,
    }


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def read_one(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Notification:
    return mark_read(db, current_user, notification_id)


@router.post("/read-all", response_model=ReadAllResponse)
def read_all(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"updated": mark_all_read(db, current_user)}
