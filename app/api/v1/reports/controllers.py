from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.v1.reports.models import ItemReport, ReportStatus, ReportType
from app.api.v1.reports.schemas import (
    ClaimCreate,
    ClaimDetail,
    ClaimResponse,
    ClaimReview,
    FoundNoticeCreate,
    HandoverRequest,
    ReportCreate,
    ReportListResponse,
    ReportOwner,
    ReportPublic,
    ReportStatusUpdate,
    ReportUpdate,
)
from app.api.v1.reports.services import (
    attach_image,
    create_claim,
    create_report,
    flag_report,
    get_claim,
    get_report_for_user,
    handover_report,
    list_reports,
    review_claim,
    send_found_notice,
    transition_report_status,
    update_report,
)
from app.api.v1.users.models import User
from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError, ValidationAppError
from app.db.session import get_db
from app.dependencies.auth import get_current_user, get_optional_current_user

router = APIRouter(prefix="/reports", tags=["reports"])


def report_payload(report: ItemReport, viewer_id: int | None = None) -> dict:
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
        "is_mine": viewer_id is not None and report.reporter_id == viewer_id,
    }


def owner_payload(report: ItemReport, viewer_id: int | None = None) -> dict:
    payload = report_payload(report, viewer_id)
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
    return owner_payload(create_report(db, current_user, request), current_user.id)


@router.get("", response_model=ReportListResponse)
def list_all(
    report_type: ReportType | None = Query(default=None, alias="type"),
    category_id: int | None = None,
    location_id: int | None = None,
    report_status: ReportStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, min_length=1, max_length=120),
    mine: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if mine and current_user is None:
        raise UnauthorizedError("Authentication required")
    reports, total = list_reports(
        db,
        report_type=report_type,
        category_id=category_id,
        location_id=location_id,
        status=report_status,
        query=q,
        page=page,
        page_size=page_size,
        reporter_id=current_user.id if mine and current_user else None,
    )
    return {
        "items": [
            report_payload(report, current_user.id if current_user else None)
            for report in reports
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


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
    viewer_id = current_user.id if current_user else None
    if is_owner or is_staff:
        return owner_payload(report, viewer_id)
    return report_payload(report, viewer_id)


@router.patch("/{report_id}", response_model=ReportOwner)
def update(
    report_id: int,
    request: ReportUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    return owner_payload(
        update_report(db, report, current_user, request), current_user.id
    )


@router.patch("/{report_id}/status", response_model=ReportOwner)
def change_status(
    report_id: int,
    request: ReportStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    return owner_payload(
        transition_report_status(db, report, current_user, request.status),
        current_user.id,
    )


@router.post("/{report_id}/flag", status_code=status.HTTP_204_NO_CONTENT)
def flag(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    flag_report(db, get_report_for_user(db, report_id, current_user), current_user)


@router.post("/{report_id}/found-notice", status_code=status.HTTP_204_NO_CONTENT)
def found_notice(
    report_id: int,
    request: FoundNoticeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Let a finder tell the owner of a LOST report that they have the item."""
    send_found_notice(
        db,
        get_report_for_user(db, report_id, current_user),
        current_user,
        request.message,
    )


@router.post("/{report_id}/image", response_model=ReportOwner)
def upload_image(
    report_id: int,
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    if report.reporter_id != current_user.id and current_user.role.value not in {
        "MODERATOR",
        "ADMIN",
    }:
        raise ForbiddenError("Only the report owner or staff can upload an image")
    allowed_types = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    extension = allowed_types.get(image.content_type or "")
    if extension is None:
        raise ValidationAppError("Only JPEG, PNG, and WebP images are supported")

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    image_key = f"{uuid4().hex}{extension}"
    destination = upload_dir / image_key
    max_bytes = settings.max_upload_mb * 1024 * 1024
    size = 0
    try:
        with destination.open("wb") as file:
            while chunk := image.file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise ValidationAppError(
                        f"Image must be no larger than {settings.max_upload_mb} MB"
                    )
                file.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        image.file.close()

    if report.image_key:
        old_image = upload_dir / Path(report.image_key).name
        old_image.unlink(missing_ok=True)
    return owner_payload(attach_image(db, report, image_key), current_user.id)


@router.post(
    "/{report_id}/claims",
    response_model=ClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
def claim_report(
    report_id: int,
    request: ClaimCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClaimResponse:
    report = get_report_for_user(db, report_id, current_user)
    return create_claim(db, report, current_user, request)


@router.get("/{report_id}/claims", response_model=list[ClaimDetail])
def list_claims(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list:
    report = get_report_for_user(db, report_id, current_user)
    if report.reporter_id != current_user.id and current_user.role.value not in {
        "MODERATOR",
        "ADMIN",
    }:
        raise ForbiddenError("Only the report owner or staff can view claims")
    return [
        {
            **ClaimResponse.model_validate(claim).model_dump(),
            "claimant_name": claim.claimant.name,
        }
        for claim in report.claims
    ]


@router.patch("/claims/{claim_id}", response_model=ClaimResponse)
def review(
    claim_id: int,
    request: ClaimReview,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClaimResponse:
    return review_claim(db, get_claim(db, claim_id), current_user, request)


@router.post("/{report_id}/handover", response_model=ReportOwner)
def handover(
    report_id: int,
    request: HandoverRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = get_report_for_user(db, report_id, current_user)
    return owner_payload(
        handover_report(db, report, current_user, request), current_user.id
    )
