from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.api.v1.users.models import User


class ReportType(StrEnum):
    LOST = "LOST"
    FOUND = "FOUND"


class ReportStatus(StrEnum):
    OPEN = "OPEN"
    MATCHED = "MATCHED"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class ModerationStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    FLAGGED = "FLAGGED"
    HIDDEN = "HIDDEN"


class CustodyType(StrEnum):
    WITH_FINDER = "WITH_FINDER"
    HANDED_TO_STAFF = "HANDED_TO_STAFF"
    WITH_SECURITY = "WITH_SECURITY"


class ClaimStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    building: Mapped[str] = mapped_column(String(120))
    area: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )


class ItemReport(Base):
    __tablename__ = "item_reports"
    __table_args__ = (
        Index("ix_item_reports_type", "type"),
        Index("ix_item_reports_status", "status"),
        Index("ix_item_reports_moderation_status", "moderation_status"),
        Index("ix_item_reports_category_id", "category_id"),
        Index("ix_item_reports_location_id", "location_id"),
        Index("ix_item_reports_event_date", "event_date"),
        Index("ix_item_reports_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[ReportType]
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    event_date: Mapped[date] = mapped_column(Date)
    image_key: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[ReportStatus] = mapped_column(
        default=ReportStatus.OPEN, server_default=ReportStatus.OPEN.value
    )
    moderation_status: Mapped[ModerationStatus] = mapped_column(
        default=ModerationStatus.PENDING, server_default=ModerationStatus.PENDING.value
    )
    custody_type: Mapped[CustodyType | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    reporter: Mapped["User"] = relationship(
        back_populates="reports", foreign_keys=[reporter_id]
    )
    category: Mapped[Category] = relationship()
    location: Mapped[Location] = relationship()
    claims: Mapped[list["Claim"]] = relationship(back_populates="report")


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        Index("ix_claims_report_id", "report_id"),
        Index("ix_claims_claimant_id", "claimant_id"),
        Index(
            "uq_claims_active_report_claimant",
            "report_id",
            "claimant_id",
            unique=True,
            postgresql_where=text("status IN ('PENDING', 'APPROVED')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("item_reports.id"))
    claimant_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    evidence_text: Mapped[str] = mapped_column(Text)
    status: Mapped[ClaimStatus] = mapped_column(
        default=ClaimStatus.PENDING, server_default=ClaimStatus.PENDING.value
    )
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    report: Mapped[ItemReport] = relationship(back_populates="claims")
    claimant: Mapped["User"] = relationship(foreign_keys=[claimant_id])
    reviewer: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by])


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "is_read"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(String(500))
    related_report_id: Mapped[int | None] = mapped_column(ForeignKey("item_reports.id"))
    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Flag(Base):
    __tablename__ = "flags"
    __table_args__ = (UniqueConstraint("report_id", "reporter_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("item_reports.id"))
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
