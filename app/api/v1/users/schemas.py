from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.api.v1.users.models import AccountStatus, UserRole


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    student_id: str | None
    role: UserRole
    account_status: AccountStatus
    created_at: datetime


class UserProfileUpdate(BaseModel):
    name: str | None = None
    student_id: str | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    building: str
    area: str
