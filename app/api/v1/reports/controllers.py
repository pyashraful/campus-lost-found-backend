from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.reports.models import ItemReport
from app.api.v1.reports.schemas import (
    ReportCreate,
    ReportOwner,
    ReportPublic,
    ReportUpdate,
)
from app.api.v1.reports.services import (
    create_report,
    get_report_for_user,
    update_report,
)
from app.api.v1.users.models import User
from app.db.session import get_db
from app.dependencies.auth import get_current_user, get_optional_current_user

router = APIRouter(prefix="/reports", tags=["reports"])


def report_payload(report: ItemReport) -> dict:
    return {
        "id": report.id,
        "type": report.type,
        "title": report.title,
        "description": report.description,
        "category": report.category,
        "location": report.location,
        "event_date": report.event_date,
        "status": report.status,
        "image_url": f"/media/{report.image_key}" if report.image_key else None,
        "created_at": report.created_at,
        "reporter_display_name": report.reporter.name,
    }


def owner_payload(report: ItemReport) -> dict:
    payload = report_payload(report)
    payload.update(
        {
            "moderation_status": report.moderation_status,
            "custody_type": report.custody_type,
            "claim_count": len(report.claims),
        }
    )
    return payload


@router.post("", response_model=ReportOwner, status_code=201)
def create(
    request: ReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return owner_payload(create_report(db, current_user, request))


@router.get("/{report_id}", response_model=ReportPublic | ReportOwner)
def get_one(
    report_id: int,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    is_owner = current_user is not None and report.reporter_id == current_user.id
    is_staff = current_user is not None and current_user.role.value in {
        "MODERATOR",
        "ADMIN",
    }
    return owner_payload(report) if is_owner or is_staff else report_payload(report)


@router.patch("/{report_id}", response_model=ReportOwner)
def update(
    report_id: int,
    request: ReportUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    return owner_payload(update_report(db, report, current_user, request))
