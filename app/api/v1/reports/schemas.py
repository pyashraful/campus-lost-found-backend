from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.v1.reports.models import (
    CustodyType,
    ModerationStatus,
    ReportStatus,
    ReportType,
)


class ReportCreate(BaseModel):
    type: ReportType
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=1, max_length=5000)
    category_id: int
    location_id: int
    event_date: date
    custody_type: CustodyType | None = None

    @field_validator("event_date")
    @classmethod
    def event_date_not_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("event_date cannot be in the future")
        return value


class ReportUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    category_id: int | None = None
    location_id: int | None = None
    event_date: date | None = None
    custody_type: CustodyType | None = None


class CategoryBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LocationBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    building: str
    area: str


class ReportPublic(BaseModel):
    id: int
    type: ReportType
    title: str
    description: str
    category: CategoryBrief
    location: LocationBrief
    event_date: date
    status: ReportStatus
    image_url: str | None = None
    created_at: datetime
    reporter_display_name: str


class ReportOwner(ReportPublic):
    moderation_status: ModerationStatus
    custody_type: CustodyType | None
    claim_count: int
