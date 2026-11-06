from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, ItemReport, Location
from app.api.v1.reports.schemas import ReportCreate, ReportUpdate
from app.api.v1.users.models import User, UserRole
from app.core.errors import ForbiddenError, NotFoundError, ValidationAppError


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
