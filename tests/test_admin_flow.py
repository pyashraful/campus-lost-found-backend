from datetime import date
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, Location
from app.api.v1.users.models import User, UserRole
from tests.conftest import test_engine

API = "/api/v1"
_ids = count(1)


@pytest.fixture(autouse=True)
def require_schema() -> None:
    try:
        tables = set(inspect(test_engine).get_table_names())
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Test database unavailable: {exc}")
    if "claims" not in tables:
        pytest.skip("Test database has no schema; run alembic upgrade head first.")


def make_user(client: TestClient, name: str, db: Session, role: UserRole | None = None):
    email = f"{name.lower()}{next(_ids)}@example.com"
    client.post(
        f"{API}/auth/register",
        json={"name": name, "email": email, "password": "Password123"},
    )
    if role is not None:
        user = db.scalar(select(User).where(User.email == email))
        user.role = role
        db.commit()
    token = client.post(
        f"{API}/auth/login", json={"email": email, "password": "Password123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, email


@pytest.fixture
def ids(db_session: Session) -> tuple[int, int]:
    category = Category(name="Wallet")
    location = Location(building="Library", area="Ground floor")
    db_session.add_all([category, location])
    db_session.commit()
    return category.id, location.id


def found_report(client, headers, ids) -> int:
    response = client.post(
        f"{API}/reports",
        headers=headers,
        json={
            "type": "FOUND",
            "title": "Black leather wallet",
            "description": "Found near the entrance",
            "category_id": ids[0],
            "location_id": ids[1],
            "event_date": date.today().isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_full_recovery_flow_with_pickup_note(client, db_session, ids) -> None:
    finder, _ = make_user(client, "Finder", db_session)
    owner, _ = make_user(client, "Owner", db_session)
    report_id = found_report(client, finder, ids)

    claim = client.post(
        f"{API}/reports/{report_id}/claims",
        headers=owner,
        json={"evidence_text": "Red card inside"},
    )
    assert claim.status_code == 201
    claim_id = claim.json()["id"]

    # The finder sees who claimed and the proof.
    listed = client.get(f"{API}/reports/{report_id}/claims", headers=finder)
    assert listed.status_code == 200
    assert listed.json()[0]["claimant_name"] == "Owner"
    assert listed.json()[0]["evidence_text"] == "Red card inside"
    # A bystander cannot.
    other, _ = make_user(client, "Other", db_session)
    assert (
        client.get(f"{API}/reports/{report_id}/claims", headers=other).status_code
        == 403
    )

    # Approve with a pickup note; the claimant is told where to go.
    approved = client.patch(
        f"{API}/reports/claims/{claim_id}",
        headers=finder,
        json={"status": "APPROVED", "review_note": "Library desk, 9-5"},
    )
    assert approved.status_code == 200
    notes = client.get(f"{API}/notifications", headers=owner).json()["items"]
    assert any("Pickup: Library desk, 9-5" in n["message"] for n in notes)
    mine = client.get(f"{API}/claims/mine", headers=owner).json()
    assert mine[0]["review_note"] == "Library desk, 9-5"

    handover = client.post(
        f"{API}/reports/{report_id}/handover",
        headers=finder,
        json={"custody_type": "WITH_FINDER", "claim_id": claim_id},
    )
    assert handover.status_code == 200
    assert handover.json()["status"] == "RESOLVED"


def test_rejection_reason_reaches_claimant(client, db_session, ids) -> None:
    finder, _ = make_user(client, "Finder", db_session)
    owner, _ = make_user(client, "Owner", db_session)
    report_id = found_report(client, finder, ids)
    claim_id = client.post(
        f"{API}/reports/{report_id}/claims",
        headers=owner,
        json={"evidence_text": "guess"},
    ).json()["id"]
    client.patch(
        f"{API}/reports/claims/{claim_id}",
        headers=finder,
        json={"status": "REJECTED", "review_note": "Colour does not match"},
    )
    notes = client.get(f"{API}/notifications", headers=owner).json()["items"]
    assert any("Reason: Colour does not match" in n["message"] for n in notes)


def test_flag_then_staff_hides_and_restores(client, db_session, ids) -> None:
    finder, _ = make_user(client, "Finder", db_session)
    user, _ = make_user(client, "Viewer", db_session)
    mod, _ = make_user(client, "Mod", db_session, UserRole.MODERATOR)
    report_id = found_report(client, finder, ids)

    assert (
        client.post(f"{API}/reports/{report_id}/flag", headers=finder).status_code
        == 422
    )
    assert (
        client.post(f"{API}/reports/{report_id}/flag", headers=user).status_code == 204
    )

    flagged = client.get(
        f"{API}/admin/reports", headers=mod, params={"moderation_status": "FLAGGED"}
    ).json()
    assert [r["id"] for r in flagged] == [report_id]
    assert client.get(f"{API}/admin/stats", headers=mod).json()["flagged_reports"] == 1

    hide = client.patch(
        f"{API}/admin/reports/{report_id}/moderation",
        headers=mod,
        json={"moderation_status": "HIDDEN"},
    )
    assert hide.status_code == 200
    feed = client.get(f"{API}/reports").json()["items"]
    assert feed == []

    client.patch(
        f"{API}/admin/reports/{report_id}/moderation",
        headers=mod,
        json={"moderation_status": "APPROVED"},
    )
    assert len(client.get(f"{API}/reports").json()["items"]) == 1


def test_admin_endpoints_are_role_protected(client, db_session, ids) -> None:
    user, _ = make_user(client, "Plain", db_session)
    mod, _ = make_user(client, "Mod", db_session, UserRole.MODERATOR)
    for path in ("/admin/stats", "/admin/claims", "/admin/reports", "/admin/users"):
        assert client.get(f"{API}{path}", headers=user).status_code == 403
    assert client.get(f"{API}/admin/stats").status_code == 401
    # Moderators moderate but do not manage accounts.
    assert client.get(f"{API}/admin/claims", headers=mod).status_code == 200
    assert client.get(f"{API}/admin/users", headers=mod).status_code == 403


def test_staff_claim_queue_and_review(client, db_session, ids) -> None:
    finder, _ = make_user(client, "Finder", db_session)
    owner, _ = make_user(client, "Owner", db_session)
    mod, _ = make_user(client, "Mod", db_session, UserRole.MODERATOR)
    report_id = found_report(client, finder, ids)
    claim_id = client.post(
        f"{API}/reports/{report_id}/claims",
        headers=owner,
        json={"evidence_text": "scratch on the left"},
    ).json()["id"]

    queue = client.get(f"{API}/admin/claims", headers=mod).json()
    assert queue[0]["claimant_name"] == "Owner"
    assert queue[0]["report_title"] == "Black leather wallet"
    assert client.get(f"{API}/admin/stats", headers=mod).json()["pending_claims"] == 1

    reviewed = client.patch(
        f"{API}/reports/claims/{claim_id}",
        headers=mod,
        json={"status": "APPROVED", "review_note": "Security desk"},
    )
    assert reviewed.status_code == 200
    assert client.get(f"{API}/admin/claims", headers=mod).json() == []


def test_admin_manages_users(client, db_session) -> None:
    admin, admin_email = make_user(client, "Boss", db_session, UserRole.ADMIN)
    victim, victim_email = make_user(client, "Victim", db_session)
    users = client.get(f"{API}/admin/users", headers=admin, params={"q": "victim"})
    victim_id = users.json()[0]["id"]

    promoted = client.patch(
        f"{API}/admin/users/{victim_id}", headers=admin, json={"role": "MODERATOR"}
    )
    assert promoted.json()["role"] == "MODERATOR"

    client.patch(
        f"{API}/admin/users/{victim_id}",
        headers=admin,
        json={"account_status": "SUSPENDED"},
    )
    # A suspended user's token stops working immediately.
    assert client.get(f"{API}/auth/me", headers=victim).status_code == 401

    me = client.get(f"{API}/auth/me", headers=admin).json()
    own = client.patch(
        f"{API}/admin/users/{me['id']}", headers=admin, json={"role": "USER"}
    )
    assert own.status_code == 422
