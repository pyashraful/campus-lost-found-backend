"""In-app notifications.

``notify`` only adds a row to the caller's session and never commits, so each
notification is written in the same transaction as the workflow change that
triggered it. Messages are built from public report data only and must never
include claim evidence or other private fields.
"""

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.v1.notifications.models import Notification
from app.api.v1.notifications.schemas import NotificationType
from app.api.v1.reports.models import ItemReport
from app.api.v1.users.models import User
from app.core.errors import NotFoundError

MAX_TITLE_IN_MESSAGE = 80


def _title(report: ItemReport) -> str:
    title = report.title.strip()
    if len(title) > MAX_TITLE_IN_MESSAGE:
        title = title[: MAX_TITLE_IN_MESSAGE - 1] + "…"
    return f'"{title}"'


def notify(
    db: Session,
    user_id: int,
    type: NotificationType,
    message: str,
    report_id: int | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        type=type.value,
        message=message[:500],
        related_report_id=report_id,
    )
    db.add(notification)
    return notification


def notify_claim_submitted(db: Session, report: ItemReport) -> None:
    notify(
        db,
        report.reporter_id,
        NotificationType.CLAIM_SUBMITTED,
        f"A new claim was submitted on your report {_title(report)}.",
        report.id,
    )


def notify_item_found(
    db: Session, report: ItemReport, finder: User, message: str
) -> None:
    """Tell the owner of a LOST report that someone says they found it."""
    text = (
        f"{finder.name} says they found your lost item {_title(report)}. "
        f"Message: {message.strip()}"
    )
    notify(db, report.reporter_id, NotificationType.ITEM_FOUND_NOTICE, text, report.id)


def notify_claim_approved(
    db: Session, report: ItemReport, claimant_id: int, note: str | None = None
) -> None:
    message = f"Your claim on {_title(report)} was approved. "
    # The reviewer's pickup note is written for the claimant, so it belongs here.
    message += (
        f"Pickup: {note.strip()}"
        if note and note.strip()
        else "Arrange the handover with the reporter."
    )
    notify(db, claimant_id, NotificationType.CLAIM_APPROVED, message, report.id)


def notify_claim_rejected(
    db: Session, report: ItemReport, claimant_id: int, note: str | None = None
) -> None:
    message = f"Your claim on {_title(report)} was not approved."
    if note and note.strip():
        message += f" Reason: {note.strip()}"
    notify(db, claimant_id, NotificationType.CLAIM_REJECTED, message, report.id)


def notify_report_resolved(
    db: Session, report: ItemReport, claimant_id: int | None
) -> None:
    notify(
        db,
        report.reporter_id,
        NotificationType.REPORT_RESOLVED,
        f"Your report {_title(report)} has been marked as resolved.",
        report.id,
    )
    if claimant_id is not None and claimant_id != report.reporter_id:
        notify(
            db,
            claimant_id,
            NotificationType.REPORT_RESOLVED,
            f"The handover for {_title(report)} is complete.",
            report.id,
        )


def list_notifications(
    db: Session, user: User, *, unread_only: bool, limit: int, offset: int
) -> tuple[list[Notification], int, int]:
    filters = [Notification.user_id == user.id]
    if unread_only:
        filters.append(Notification.is_read.is_(False))
    total = (
        db.scalar(select(func.count()).select_from(Notification).where(*filters)) or 0
    )
    unread_count = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
        or 0
    )
    items = list(
        db.scalars(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total, unread_count


def mark_read(db: Session, user: User, notification_id: int) -> Notification:
    # Another user's notification is reported as missing so ids are not leaked.
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id
        )
    )
    if notification is None:
        raise NotFoundError("Notification not found")
    if not notification.is_read:
        notification.is_read = True
        db.commit()
        db.refresh(notification)
    return notification


def mark_all_read(db: Session, user: User) -> int:
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
    return result.rowcount or 0
