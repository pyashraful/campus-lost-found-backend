from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.reports.controllers import report_payload
from app.api.v1.reports.models import Claim
from app.api.v1.reports.schemas import ClaimResponse, MyClaimResponse
from app.api.v1.reports.services import (
    get_claim,
    list_my_claims,
    withdraw_claim,
)
from app.api.v1.users.models import User
from app.db.session import get_db
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/claims", tags=["claims"])


def my_claim_payload(claim: Claim) -> dict:
    return {
        "id": claim.id,
        "report_id": claim.report_id,
        "claimant_id": claim.claimant_id,
        "evidence_text": claim.evidence_text,
        "status": claim.status,
        "reviewed_by": claim.reviewed_by,
        "reviewed_at": claim.reviewed_at,
        "review_note": claim.review_note,
        "created_at": claim.created_at,
        "report": report_payload(claim.report),
    }


@router.get("/mine", response_model=list[MyClaimResponse])
def my_claims(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [my_claim_payload(claim) for claim in list_my_claims(db, current_user)]


@router.post("/{claim_id}/withdraw", response_model=ClaimResponse)
def withdraw(
    claim_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Claim:
    return withdraw_claim(db, get_claim(db, claim_id), current_user)
