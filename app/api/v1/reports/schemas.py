from datetime import date, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.v1.reports.models import (
    ClaimStatus,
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
        # One day of slack: a client ahead of the server's clock (timezone)
        # can legitimately send "today" as tomorrow's date here.
        if value > date.today() + timedelta(days=1):
            raise ValueError("event_date cannot be in the future")
        return value


class ReportUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    category_id: int | None = None
    location_id: int | None = None
    event_date: date | None = None
    custody_type: CustodyType | None = None


class ReportStatusUpdate(BaseModel):
    status: ReportStatus


class ReportListResponse(BaseModel):
    items: list["ReportPublic"]
    total: int
    page: int
    page_size: int


class ClaimCreate(BaseModel):
    evidence_text: str = Field(min_length=1, max_length=5000)


class FoundNoticeCreate(BaseModel):
    """A finder's note to the owner of a LOST report (where to meet, contact)."""

    message: str = Field(min_length=1, max_length=300)


class ClaimReview(BaseModel):
    status: ClaimStatus
    review_note: str | None = Field(default=None, max_length=5000)

    @field_validator("status")
    @classmethod
    def status_must_be_reviewable(cls, value: ClaimStatus) -> ClaimStatus:
        if value not in {ClaimStatus.APPROVED, ClaimStatus.REJECTED}:
            raise ValueError("Claim status must be APPROVED or REJECTED")
        return value


class ClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: int
    claimant_id: int
    evidence_text: str
    status: ClaimStatus
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime


class ClaimDetail(ClaimResponse):
    """A claim as the report owner or staff sees it, with who filed it."""

    claimant_name: str


class HandoverRequest(BaseModel):
    custody_type: CustodyType
    claim_id: int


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
    # True when the signed-in viewer posted this report (never exposes ids).
    is_mine: bool = False


class ReportOwner(ReportPublic):
    moderation_status: ModerationStatus
    custody_type: CustodyType | None
    claim_count: int


class MyClaimResponse(ClaimResponse):
    """A claim the signed-in user filed, with the report it was filed on."""

    report: ReportPublic
