"""Staff and admin endpoints.

Moderators and admins ("staff") can see the whole system and moderate it;
only admins can manage user accounts. No schema changes are needed: this
module only reads existing tables and flips existing status columns.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.reports.models import (
    Claim,
    ClaimStatus,
    ItemReport,
    ModerationStatus,
    ReportStatus,
)
from app.api.v1.users.models import AccountStatus, User, UserRole
from app.core.errors import NotFoundError, ValidationAppError
from app.db.session import get_db
from app.dependencies.auth import require_admin, require_staff

router = APIRouter(prefix="/admin", tags=["admin"])


class StatsResponse(BaseModel):
    open_reports: int
    matched_reports: int
    resolved_reports: int
    pending_claims: int
    flagged_reports: int
    hidden_reports: int
    users: int
    suspended_users: int


class AdminReportItem(BaseModel):
    id: int
    type: str
    title: str
    status: str
    moderation_status: str
    reporter_id: int
    reporter_name: str
    created_at: datetime


class AdminClaimItem(BaseModel):
    id: int
    report_id: int
    report_title: str
    report_type: str
    claimant_id: int
    claimant_name: str
    evidence_text: str
    status: str
    review_note: str | None
    created_at: datetime


class AdminUserItem(BaseModel):
    id: int
    name: str
    email: str
    student_id: str | None
    role: str
    account_status: str
    created_at: datetime


class ModerationUpdate(BaseModel):
    moderation_status: Literal["APPROVED", "FLAGGED", "HIDDEN"]


class UserUpdate(BaseModel):
    role: UserRole | None = None
    account_status: AccountStatus | None = None


def _count(db: Session, *filters) -> int:
    return db.scalar(select(func.count()).select_from(ItemReport).where(*filters)) or 0


@router.get("/stats", response_model=StatsResponse)
def stats(
    _: User = Depends(require_staff), db: Session = Depends(get_db)
) -> StatsResponse:
    return StatsResponse(
        open_reports=_count(db, ItemReport.status == ReportStatus.OPEN),
        matched_reports=_count(db, ItemReport.status == ReportStatus.MATCHED),
        resolved_reports=_count(db, ItemReport.status == ReportStatus.RESOLVED),
        pending_claims=db.scalar(
            select(func.count())
            .select_from(Claim)
            .where(Claim.status == ClaimStatus.PENDING)
        )
        or 0,
        flagged_reports=_count(
            db, ItemReport.moderation_status == ModerationStatus.FLAGGED
        ),
        hidden_reports=_count(
            db, ItemReport.moderation_status == ModerationStatus.HIDDEN
        ),
        users=db.scalar(select(func.count()).select_from(User)) or 0,
        suspended_users=db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.account_status == AccountStatus.SUSPENDED)
        )
        or 0,
    )


@router.get("/claims", response_model=list[AdminClaimItem])
def claims(
    status: ClaimStatus | None = ClaimStatus.PENDING,
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[AdminClaimItem]:
    query = select(Claim).order_by(Claim.created_at.desc()).limit(limit)
    if status is not None:
        query = query.where(Claim.status == status)
    return [
        AdminClaimItem(
            id=c.id,
            report_id=c.report_id,
            report_title=c.report.title,
            report_type=c.report.type.value,
            claimant_id=c.claimant_id,
            claimant_name=c.claimant.name,
            evidence_text=c.evidence_text,
            status=c.status.value,
            review_note=c.review_note,
            created_at=c.created_at,
        )
        for c in db.scalars(query)
    ]


@router.get("/reports", response_model=list[AdminReportItem])
def reports(
    moderation_status: ModerationStatus | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[AdminReportItem]:
    query = select(ItemReport).order_by(ItemReport.created_at.desc()).limit(limit)
    if moderation_status is not None:
        query = query.where(ItemReport.moderation_status == moderation_status)
    if q and q.strip():
        query = query.where(ItemReport.title.ilike(f"%{q.strip()}%"))
    return [
        AdminReportItem(
            id=r.id,
            type=r.type.value,
            title=r.title,
            status=r.status.value,
            moderation_status=r.moderation_status.value,
            reporter_id=r.reporter_id,
            reporter_name=r.reporter.name,
            created_at=r.created_at,
        )
        for r in db.scalars(query)
    ]


@router.patch("/reports/{report_id}/moderation", response_model=AdminReportItem)
def moderate(
    report_id: int,
    request: ModerationUpdate,
    _: User = Depends(require_staff),
    db: Session = Depends(get_db),
) -> AdminReportItem:
    report = db.get(ItemReport, report_id)
    if report is None:
        raise NotFoundError("Report not found")
    report.moderation_status = ModerationStatus(request.moderation_status)
    db.commit()
    db.refresh(report)
    return AdminReportItem(
        id=report.id,
        type=report.type.value,
        title=report.title,
        status=report.status.value,
        moderation_status=report.moderation_status.value,
        reporter_id=report.reporter_id,
        reporter_name=report.reporter.name,
        created_at=report.created_at,
    )


def _user_item(u: User) -> AdminUserItem:
    return AdminUserItem(
        id=u.id,
        name=u.name,
        email=u.email,
        student_id=u.student_id,
        role=u.role.value,
        account_status=u.account_status.value,
        created_at=u.created_at,
    )


@router.get("/users", response_model=list[AdminUserItem])
def users(
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminUserItem]:
    query = select(User).order_by(User.created_at.desc()).limit(limit)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.where(or_(User.name.ilike(like), User.email.ilike(like)))
    return [_user_item(u) for u in db.scalars(query)]


@router.patch("/users/{user_id}", response_model=AdminUserItem)
def update_user(
    user_id: int,
    request: UserUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminUserItem:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if user.id == admin.id:
        raise ValidationAppError("You cannot change your own role or status")
    if request.role is not None:
        user.role = request.role
    if request.account_status is not None:
        user.account_status = request.account_status
    db.commit()
    db.refresh(user)
    return _user_item(user)
