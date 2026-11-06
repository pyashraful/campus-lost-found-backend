from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, Location
from app.api.v1.users.models import User, UserRole
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal

CATEGORIES = (
    "ID Card",
    "Wallet",
    "Phone",
    "Laptop",
    "Keys",
    "Bag",
    "Calculator",
    "Others",
)
LOCATIONS = (
    ("Main Building", "Reception"),
    ("Main Building", "Library"),
    ("Science Building", "First Floor"),
    ("Administration", "Student Affairs"),
    ("Cafeteria", "Main Hall"),
    ("Auditorium", "Entrance"),
    ("Dormitory", "Lobby"),
    ("Sports Complex", "Ground Floor"),
    ("Engineering Building", "Lab Area"),
    ("Parking", "Bike Stand"),
)


def seed(db: Session) -> None:
    for name in CATEGORIES:
        if db.scalar(select(Category).where(Category.name == name)) is None:
            db.add(Category(name=name))
    for building, area in LOCATIONS:
        if (
            db.scalar(
                select(Location).where(
                    Location.building == building, Location.area == area
                )
            )
            is None
        ):
            db.add(Location(building=building, area=area))
    admin = db.scalar(select(User).where(User.email == settings.admin_email))
    if admin is None:
        db.add(
            User(
                name=settings.admin_name,
                email=settings.admin_email,
                password_hash=hash_password(settings.admin_password),
                role=UserRole.ADMIN,
            )
        )
    db.commit()


if __name__ == "__main__":
    try:
        with SessionLocal() as session:
            seed(session)
    except OperationalError as exc:
        raise RuntimeError(
            "Database tables are missing; review and apply the Alembic migration "
            "with `uv run alembic upgrade head` first."
        ) from exc
