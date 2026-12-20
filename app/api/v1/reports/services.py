from datetime import UTC, datetime

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.v1.notifications.services import (
    notify_claim_approved,
    notify_claim_rejected,
    notify_claim_submitted,
    notify_item_found,
    notify_report_resolved,
)
from app.api.v1.reports.models import (
    Category,
    Claim,
    ClaimStatus,
    ItemReport,
    Location,
    ModerationStatus,
    ReportStatus,
    ReportType,
)
from app.api.v1.reports.schemas import (
    ClaimCreate,
    ClaimReview,
    HandoverRequest,
    ReportCreate,
    ReportUpdate,
)
from app.api.v1.users.models import User, UserRole
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)


def get_active_category_and_location(
    db: Session, category_id: int, location_id: int
) -> tuple[Category, Location]:
    category = db.scalar(
        select(Category).where(Category.id == category_id, Category.is_active.is_(True))
    )
    location = db.scalar(
        select(Location).where(Location.id == location_id, Location.is_active.is_(True))
    )
    if category is None or location is None:
        raise ValidationAppError("Category and location must be active")
    return category, location


def create_report(db: Session, user: User, request: ReportCreate) -> ItemReport:
    get_active_category_and_location(db, request.category_id, request.location_id)
    report = ItemReport(reporter_id=user.id, **request.model_dump())
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_report_for_user(db: Session, report_id: int, user: User | None) -> ItemReport:
    report = db.scalar(select(ItemReport).where(ItemReport.id == report_id))
    if report is None:
        raise NotFoundError("Report not found")
    is_staff = user is not None and user.role in {UserRole.MODERATOR, UserRole.ADMIN}
    if report.moderation_status.value == "HIDDEN" and (
        user is None or (report.reporter_id != user.id and not is_staff)
    ):
        raise NotFoundError("Report not found")
    return report


def update_report(
    db: Session, report: ItemReport, user: User, request: ReportUpdate
) -> ItemReport:
    is_staff = user.role in {UserRole.MODERATOR, UserRole.ADMIN}
    if report.reporter_id != user.id and not is_staff:
        raise ForbiddenError("Only the report owner or staff can edit this report")
    if report.status.value not in {"OPEN", "MATCHED"}:
        raise ValidationAppError("Only open or matched reports can be edited")
    values = request.model_dump(exclude_unset=True)
    if "category_id" in values or "location_id" in values:
        get_active_category_and_location(
            db,
            values.get("category_id", report.category_id),
            values.get("location_id", report.location_id),
        )
    for field, value in values.items():
        setattr(report, field, value)
    db.commit()
    db.refresh(report)
    return report


def list_reports(
    db: Session,
    *,
    report_type: ReportType | None,
    category_id: int | None,
    location_id: int | None,
    status: ReportStatus | None,
    query: str | None,
    page: int,
    page_size: int,
    reporter_id: int | None = None,
) -> tuple[list[ItemReport], int]:
    if reporter_id is not None:
        # "My reports": the owner still sees their own hidden reports.
        filters = [ItemReport.reporter_id == reporter_id]
    else:
        filters = [ItemReport.moderation_status != ModerationStatus.HIDDEN]
    if report_type is not None:
        filters.append(ItemReport.type == report_type)
    if category_id is not None:
        filters.append(ItemReport.category_id == category_id)
    if location_id is not None:
        filters.append(ItemReport.location_id == location_id)
    if status is not None:
        filters.append(ItemReport.status == status)
    elif reporter_id is None:
        # CLOSED means the owner/staff took the report down; keep it out of the
        # public feed unless it is asked for explicitly.
        filters.append(ItemReport.status != ReportStatus.CLOSED)
    if query:
        search = f"%{query.strip()}%"
        filters.append(
            or_(
                ItemReport.title.ilike(search),
                ItemReport.description.ilike(search),
            )
        )

    base_query = select(ItemReport).where(*filters)
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    reports = list(
        db.scalars(
            base_query.order_by(ItemReport.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return reports, total


def attach_image(db: Session, report: ItemReport, image_key: str) -> ItemReport:
    report.image_key = image_key
    db.commit()
    db.refresh(report)
    return report


def transition_report_status(
    db: Session, report: ItemReport, user: User, new_status: ReportStatus
) -> ItemReport:
    is_staff = user.role in {UserRole.MODERATOR, UserRole.ADMIN}
    if report.reporter_id != user.id and not is_staff:
        raise ForbiddenError("Only the report owner or staff can change status")
    allowed: dict[ReportStatus, set[ReportStatus]] = {
        ReportStatus.OPEN: {ReportStatus.MATCHED, ReportStatus.CLOSED},
        ReportStatus.MATCHED: {
            ReportStatus.OPEN,
            ReportStatus.RESOLVED,
            ReportStatus.CLOSED,
        },
        ReportStatus.RESOLVED: {ReportStatus.CLOSED},
        ReportStatus.CLOSED: set(),
    }
    if new_status not in allowed[report.status]:
        raise ValidationAppError(
            f"Cannot change report status from {report.status} to {new_status}"
        )
    report.status = new_status
    report.resolved_at = (
        datetime.now(UTC) if new_status == ReportStatus.RESOLVED else None
    )
    if new_status == ReportStatus.RESOLVED:
        approved_claimant_id = db.scalar(
            select(Claim.claimant_id).where(
                Claim.report_id == report.id, Claim.status == ClaimStatus.APPROVED
            )
        )
        notify_report_resolved(db, report, approved_claimant_id)
    db.commit()
    db.refresh(report)
    return report


def flag_report(db: Session, report: ItemReport, user: User) -> ItemReport:
    if report.reporter_id == user.id:
        raise ValidationAppError("You cannot report your own report")
    if report.moderation_status == ModerationStatus.APPROVED:
        # Staff already reviewed and cleared it; do not re-queue it.
        return report
    if report.moderation_status != ModerationStatus.HIDDEN:
        report.moderation_status = ModerationStatus.FLAGGED
        db.commit()
        db.refresh(report)
    return report


def send_found_notice(
    db: Session, report: ItemReport, finder: User, message: str
) -> None:
    if report.type != ReportType.LOST:
        raise ValidationAppError("Only lost reports can receive a found notice")
    if report.reporter_id == finder.id:
        raise ValidationAppError("You cannot send a found notice on your own report")
    if report.status in {ReportStatus.RESOLVED, ReportStatus.CLOSED}:
        raise ValidationAppError("This report is no longer open")
    notify_item_found(db, report, finder, message)
    db.commit()


def create_claim(
    db: Session, report: ItemReport, claimant: User, request: ClaimCreate
) -> Claim:
    if report.type != ReportType.FOUND:
        raise ValidationAppError("Only found reports can receive claims")
    if report.reporter_id == claimant.id:
        raise ValidationAppError("You cannot claim your own report")
    if report.status in {ReportStatus.RESOLVED, ReportStatus.CLOSED}:
        raise ValidationAppError("This report is no longer claimable")
    existing = db.scalar(
        select(Claim).where(
            Claim.report_id == report.id,
            Claim.claimant_id == claimant.id,
            Claim.status.in_([ClaimStatus.PENDING, ClaimStatus.APPROVED]),
        )
    )
    if existing is not None:
        raise ConflictError("You already have an active claim for this report")
    claim = Claim(
        report_id=report.id,
        claimant_id=claimant.id,
        evidence_text=request.evidence_text,
    )
    db.add(claim)
    notify_claim_submitted(db, report)
    db.commit()
    db.refresh(claim)
    return claim


def list_my_claims(db: Session, user: User) -> list[Claim]:
    return list(
        db.scalars(
            select(Claim)
            .where(
                Claim.claimant_id == user.id,
                Claim.status != ClaimStatus.WITHDRAWN,
            )
            .order_by(Claim.created_at.desc())
        )
    )


def withdraw_claim(db: Session, claim: Claim, user: User) -> Claim:
    if claim.claimant_id != user.id:
        # Do not reveal that someone else's claim exists.
        raise NotFoundError("Claim not found")
    if claim.status != ClaimStatus.PENDING:
        raise ValidationAppError("Only pending claims can be withdrawn")
    claim.status = ClaimStatus.WITHDRAWN
    db.commit()
    db.refresh(claim)
    return claim


def get_claim(db: Session, claim_id: int) -> Claim:
    claim = db.scalar(select(Claim).where(Claim.id == claim_id))
    if claim is None:
        raise NotFoundError("Claim not found")
    return claim


def review_claim(
    db: Session, claim: Claim, reviewer: User, request: ClaimReview
) -> Claim:
    if claim.report.reporter_id != reviewer.id and reviewer.role not in {
        UserRole.MODERATOR,
        UserRole.ADMIN,
    }:
        raise ForbiddenError("Only the report owner or staff can review claims")
    if claim.status != ClaimStatus.PENDING:
        raise ValidationAppError("Only pending claims can be reviewed")
    claim.status = request.status
    claim.reviewed_by = reviewer.id
    claim.reviewed_at = datetime.now(UTC)
    claim.review_note = request.review_note
    report = claim.report
    if request.status == ClaimStatus.APPROVED:
        auto_rejected_claimant_ids = list(
            db.scalars(
                select(Claim.claimant_id).where(
                    Claim.report_id == claim.report_id,
                    Claim.id != claim.id,
                    Claim.status == ClaimStatus.PENDING,
                )
            )
        )
        db.execute(
            update(Claim)
            .where(
                Claim.report_id == claim.report_id,
                Claim.id != claim.id,
                Claim.status == ClaimStatus.PENDING,
            )
            .values(
                status=ClaimStatus.REJECTED,
                reviewed_by=reviewer.id,
                reviewed_at=claim.reviewed_at,
                review_note="Another claim was approved",
            )
        )
        report.status = ReportStatus.MATCHED
        notify_claim_approved(db, report, claim.claimant_id, request.review_note)
        for claimant_id in auto_rejected_claimant_ids:
            notify_claim_rejected(db, report, claimant_id)
    else:
        notify_claim_rejected(db, report, claim.claimant_id, request.review_note)
    db.commit()
    db.refresh(claim)
    return claim


def handover_report(
    db: Session, report: ItemReport, user: User, request: HandoverRequest
) -> ItemReport:
    if report.reporter_id != user.id and user.role not in {
        UserRole.MODERATOR,
        UserRole.ADMIN,
    }:
        raise ForbiddenError("Only the report owner or staff can complete handover")
    claim = get_claim(db, request.claim_id)
    if claim.report_id != report.id or claim.status != ClaimStatus.APPROVED:
        raise ValidationAppError("Handover requires an approved claim for this report")
    if report.status != ReportStatus.MATCHED:
        raise ValidationAppError("Only matched reports can be handed over")
    report.custody_type = request.custody_type
    report.status = ReportStatus.RESOLVED
    report.resolved_at = datetime.now(UTC)
    notify_report_resolved(db, report, claim.claimant_id)
    db.commit()
    db.refresh(report)
    return report
