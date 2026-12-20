from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class NotificationType(StrEnum):
    CLAIM_SUBMITTED = "CLAIM_SUBMITTED"
    CLAIM_APPROVED = "CLAIM_APPROVED"
    CLAIM_REJECTED = "CLAIM_REJECTED"
    REPORT_RESOLVED = "REPORT_RESOLVED"
    ITEM_FOUND_NOTICE = "ITEM_FOUND_NOTICE"


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    message: str
    related_report_id: int | None
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class ReadAllResponse(BaseModel):
    updated: int
