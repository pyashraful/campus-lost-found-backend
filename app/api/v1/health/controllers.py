from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.health.schemas import HealthResponse
from app.api.v1.health.services import check_database
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    return check_database(db)
