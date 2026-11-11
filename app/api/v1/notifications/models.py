# The Notification table is defined alongside the other domain tables so the
# reviewed initial Alembic revision stays the source of truth. Re-exported here
# to keep the feature-module layout consistent.
from app.api.v1.reports.models import Notification

__all__ = ["Notification"]
