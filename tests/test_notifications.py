from datetime import date
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, Location
from tests.conftest import test_engine

API = "/api/v1"
EVIDENCE = "Secret scratch on the back and my initials A.R. inside"
_ids = count(1)


@pytest.fixture(autouse=True)
def require_schema() -> None:
    try:
        tables = set(inspect(test_engine).get_table_names())
    except Exception as exc:  # pragma: no cover - environment guard
        pytest.skip(f"Test database unavailable: {exc}")
    if "notifications" not in tables:
        pytest.skip(
            "Test database has no schema; run `uv run alembic upgrade head` "
            "against TEST_DATABASE_URL first."
        )


def make_user(client: TestClient, name: str) -> dict[str, str]:
    email = f"{name.lower()}{next(_ids)}@example.com"
    password = "Password123"
    response = client.post(
        f"{API}/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    token = client.post(
        f"{API}/auth/login", json={"email": email, "password": password}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def reference_ids(db_session: Session) -> tuple[int, int]:
    category = Category(name="Wallet")
    location = Location(building="Library", area="Ground floor")
    db_session.add_all([category, location])
    db_session.commit()
    return category.id, location.id


def make_found_report(
    client: TestClient, headers: dict[str, str], ids: tuple[int, int]
) -> int:
    response = client.post(
        f"{API}/reports",
        headers=headers,
        json={
            "type": "FOUND",
            "title": "Black leather wallet",
            "description": "Found near the library entrance",
            "category_id": ids[0],
            "location_id": ids[1],
            "event_date": date.today().isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def submit_claim(client: TestClient, headers: dict[str, str], report_id: int) -> int:
    response = client.post(
        f"{API}/reports/{report_id}/claims",
        headers=headers,
        json={"evidence_text": EVIDENCE},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def review(client: TestClient, headers: dict[str, str], claim_id: int, status: str):
    response = client.patch(
        f"{API}/reports/claims/{claim_id}", headers=headers, json={"status": status}
    )
    assert response.status_code == 200, response.text


def inbox(client: TestClient, headers: dict[str, str], **params) -> dict:
    response = client.get(f"{API}/notifications", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def types(client: TestClient, headers: dict[str, str]) -> list[str]:
    return [item["type"] for item in inbox(client, headers)["items"]]


def test_claim_submitted_notifies_reporter(api_client, reference_ids) -> None:
    finder = make_user(api_client, "Finder")
    owner = make_user(api_client, "Owner")
    report_id = make_found_report(api_client, finder, reference_ids)

    submit_claim(api_client, owner, report_id)

    body = inbox(api_client, finder)
    assert body["total"] == 1
    assert body["unread_count"] == 1
    item = body["items"][0]
    assert item["type"] == "CLAIM_SUBMITTED"
    assert item["related_report_id"] == report_id
    assert item["is_read"] is False
    assert EVIDENCE not in item["message"]
    assert types(api_client, owner) == []


def test_approval_notifies_claimant_and_auto_rejected(api_client, reference_ids):
    finder = make_user(api_client, "Finder")
    winner = make_user(api_client, "Winner")
    other = make_user(api_client, "Other")
    report_id = make_found_report(api_client, finder, reference_ids)
    winner_claim = submit_claim(api_client, winner, report_id)
    submit_claim(api_client, other, report_id)

    review(api_client, finder, winner_claim, "APPROVED")

    assert types(api_client, winner) == ["CLAIM_APPROVED"]
    assert types(api_client, other) == ["CLAIM_REJECTED"]


def test_rejection_notifies_claimant(api_client, reference_ids) -> None:
    finder = make_user(api_client, "Finder")
    claimant = make_user(api_client, "Claimant")
    report_id = make_found_report(api_client, finder, reference_ids)
    claim_id = submit_claim(api_client, claimant, report_id)

    review(api_client, finder, claim_id, "REJECTED")

    assert types(api_client, claimant) == ["CLAIM_REJECTED"]


def test_handover_notifies_reporter_and_claimant(api_client, reference_ids):
    finder = make_user(api_client, "Finder")
    claimant = make_user(api_client, "Claimant")
    report_id = make_found_report(api_client, finder, reference_ids)
    claim_id = submit_claim(api_client, claimant, report_id)
    review(api_client, finder, claim_id, "APPROVED")

    response = api_client.post(
        f"{API}/reports/{report_id}/handover",
        headers=finder,
        json={"claim_id": claim_id, "custody_type": "WITH_FINDER"},
    )
    assert response.status_code == 200, response.text

    # Newest first.
    assert types(api_client, finder) == ["REPORT_RESOLVED", "CLAIM_SUBMITTED"]
    assert types(api_client, claimant) == ["REPORT_RESOLVED", "CLAIM_APPROVED"]


def test_failed_workflow_creates_no_notification(api_client, reference_ids):
    finder = make_user(api_client, "Finder")
    report_id = make_found_report(api_client, finder, reference_ids)

    response = api_client.post(
        f"{API}/reports/{report_id}/claims",
        headers=finder,
        json={"evidence_text": EVIDENCE},
    )
    assert response.status_code == 422

    assert inbox(api_client, finder)["total"] == 0


def test_list_pagination_and_unread_filter(api_client, reference_ids) -> None:
    finder = make_user(api_client, "Finder")
    report_ids = [make_found_report(api_client, finder, reference_ids) for _ in "abc"]
    claimant = make_user(api_client, "Claimant")
    for report_id in report_ids:
        submit_claim(api_client, claimant, report_id)

    page = inbox(api_client, finder, limit=2, offset=0)
    assert page["total"] == 3 and page["limit"] == 2 and page["offset"] == 0
    assert [i["related_report_id"] for i in page["items"]] == report_ids[:0:-1]
    rest = inbox(api_client, finder, limit=2, offset=2)
    assert [i["related_report_id"] for i in rest["items"]] == [report_ids[0]]

    first_id = page["items"][0]["id"]
    api_client.patch(f"{API}/notifications/{first_id}/read", headers=finder)
    unread = inbox(api_client, finder, unread_only=True)
    assert unread["total"] == 2 and unread["unread_count"] == 2
    assert first_id not in {i["id"] for i in unread["items"]}

    too_big = api_client.get(
        f"{API}/notifications", headers=finder, params={"limit": 51}
    )
    assert too_big.status_code == 422


def test_mark_read_and_read_all(api_client, reference_ids) -> None:
    finder = make_user(api_client, "Finder")
    claimant = make_user(api_client, "Claimant")
    for _ in range(2):
        submit_claim(
            api_client, claimant, make_found_report(api_client, finder, reference_ids)
        )
    notification_id = inbox(api_client, finder)["items"][0]["id"]

    response = api_client.patch(
        f"{API}/notifications/{notification_id}/read", headers=finder
    )
    assert response.status_code == 200
    assert response.json()["is_read"] is True

    response = api_client.post(f"{API}/notifications/read-all", headers=finder)
    assert response.status_code == 200
    assert response.json() == {"updated": 1}
    assert inbox(api_client, finder)["unread_count"] == 0


def test_users_cannot_read_or_mark_others_notifications(api_client, reference_ids):
    finder = make_user(api_client, "Finder")
    claimant = make_user(api_client, "Claimant")
    intruder = make_user(api_client, "Intruder")
    submit_claim(
        api_client, claimant, make_found_report(api_client, finder, reference_ids)
    )
    notification_id = inbox(api_client, finder)["items"][0]["id"]

    assert inbox(api_client, intruder)["total"] == 0

    response = api_client.patch(
        f"{API}/notifications/{notification_id}/read", headers=intruder
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"

    response = api_client.post(f"{API}/notifications/read-all", headers=intruder)
    assert response.json() == {"updated": 0}
    assert inbox(api_client, finder)["items"][0]["is_read"] is False


def test_notifications_require_authentication(api_client) -> None:
    assert api_client.get(f"{API}/notifications").status_code == 401
    assert api_client.patch(f"{API}/notifications/1/read").status_code == 401
    assert api_client.post(f"{API}/notifications/read-all").status_code == 401


def test_found_notice_reaches_the_owner_of_a_lost_report(
    api_client, reference_ids
) -> None:
    owner = make_user(api_client, "Loser")
    finder = make_user(api_client, "Spotter")
    created = api_client.post(
        f"{API}/reports",
        headers=owner,
        json={
            "type": "LOST",
            "title": "Blue umbrella",
            "description": "Left in the lecture hall",
            "category_id": reference_ids[0],
            "location_id": reference_ids[1],
            "event_date": date.today().isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]
    url = f"{API}/reports/{report_id}/found-notice"

    # Owners cannot notify themselves; empty messages are rejected.
    assert api_client.post(url, headers=owner, json={"message": "x"}).status_code == 422
    assert api_client.post(url, headers=finder, json={"message": ""}).status_code == 422

    sent = api_client.post(url, headers=finder, json={"message": "At the front desk"})
    assert sent.status_code == 204, sent.text
    items = inbox(api_client, owner)["items"]
    assert items[0]["type"] == "ITEM_FOUND_NOTICE"
    assert "Blue umbrella" in items[0]["message"]
    assert "At the front desk" in items[0]["message"]
    assert items[0]["related_report_id"] == report_id


def test_found_notice_is_refused_on_found_reports(api_client, reference_ids) -> None:
    finder = make_user(api_client, "Finder")
    other = make_user(api_client, "Other")
    report_id = make_found_report(api_client, finder, reference_ids)
    response = api_client.post(
        f"{API}/reports/{report_id}/found-notice",
        headers=other,
        json={"message": "I have it"},
    )
    assert response.status_code == 422
