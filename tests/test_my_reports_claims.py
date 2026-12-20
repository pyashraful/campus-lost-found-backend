from datetime import date
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.v1.reports.models import Category, Location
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


def make_user(client: TestClient, name: str) -> dict[str, str]:
    email = f"{name.lower()}{next(_ids)}@example.com"
    client.post(
        f"{API}/auth/register",
        json={"name": name, "email": email, "password": "Password123"},
    )
    token = client.post(
        f"{API}/auth/login", json={"email": email, "password": "Password123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def ids(db_session: Session) -> tuple[int, int]:
    category = Category(name="Wallet")
    location = Location(building="Library", area="Ground floor")
    db_session.add_all([category, location])
    db_session.commit()
    return category.id, location.id


def make_report(client, headers, ids, type_="FOUND") -> int:
    response = client.post(
        f"{API}/reports",
        headers=headers,
        json={
            "type": type_,
            "title": "Black leather wallet",
            "description": "Found near the entrance",
            "category_id": ids[0],
            "location_id": ids[1],
            "event_date": date.today().isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_mine_filter_returns_only_own_reports(api_client, ids) -> None:
    alice = make_user(api_client, "Alice")
    bob = make_user(api_client, "Bob")
    own = make_report(api_client, alice, ids)
    make_report(api_client, bob, ids, "LOST")

    response = api_client.get(f"{API}/reports?mine=true", headers=alice)
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [own]
    assert api_client.get(f"{API}/reports").json()["total"] == 2


def test_mine_filter_requires_auth(api_client) -> None:
    response = api_client.get(f"{API}/reports?mine=true")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_my_claims_and_withdraw(api_client, ids) -> None:
    owner = make_user(api_client, "Owner")
    claimant = make_user(api_client, "Claimant")
    other = make_user(api_client, "Other")
    report_id = make_report(api_client, owner, ids)
    claim = api_client.post(
        f"{API}/reports/{report_id}/claims",
        headers=claimant,
        json={"evidence_text": "Initials A.R. inside"},
    ).json()

    mine = api_client.get(f"{API}/claims/mine", headers=claimant).json()
    assert [c["id"] for c in mine] == [claim["id"]]
    assert mine[0]["report"]["id"] == report_id
    assert api_client.get(f"{API}/claims/mine", headers=other).json() == []
    assert api_client.get(f"{API}/claims/mine").status_code == 401

    # Only the claimant can withdraw; others get 404.
    denied = api_client.post(f"{API}/claims/{claim['id']}/withdraw", headers=other)
    assert denied.status_code == 404
    ok = api_client.post(f"{API}/claims/{claim['id']}/withdraw", headers=claimant)
    assert ok.status_code == 200
    assert ok.json()["status"] == "WITHDRAWN"
    assert api_client.get(f"{API}/claims/mine", headers=claimant).json() == []

    # A withdrawn claim cannot be withdrawn again, and a new claim is allowed.
    again = api_client.post(f"{API}/claims/{claim['id']}/withdraw", headers=claimant)
    assert again.status_code == 422
    retry = api_client.post(
        f"{API}/reports/{report_id}/claims",
        headers=claimant,
        json={"evidence_text": "Second try"},
    )
    assert retry.status_code == 201


def test_cannot_withdraw_reviewed_claim(api_client, ids) -> None:
    owner = make_user(api_client, "Owner")
    claimant = make_user(api_client, "Claimant")
    report_id = make_report(api_client, owner, ids)
    claim = api_client.post(
        f"{API}/reports/{report_id}/claims",
        headers=claimant,
        json={"evidence_text": "Proof"},
    ).json()
    api_client.patch(
        f"{API}/reports/claims/{claim['id']}",
        headers=owner,
        json={"status": "APPROVED"},
    )
    response = api_client.post(f"{API}/claims/{claim['id']}/withdraw", headers=claimant)
    assert response.status_code == 422


def test_closed_reports_leave_public_feed_but_not_my_reports(api_client, ids) -> None:
    owner = make_user(api_client, "Owner")
    report_id = make_report(api_client, owner, ids)
    keep_id = make_report(api_client, owner, ids)
    closed = api_client.patch(
        f"{API}/reports/{report_id}/status", headers=owner, json={"status": "CLOSED"}
    )
    assert closed.status_code == 200

    public = api_client.get(f"{API}/reports").json()
    assert [item["id"] for item in public["items"]] == [keep_id]
    explicit = api_client.get(f"{API}/reports?status=CLOSED").json()
    assert [item["id"] for item in explicit["items"]] == [report_id]
    mine = api_client.get(f"{API}/reports?mine=true", headers=owner).json()
    assert {item["id"] for item in mine["items"]} == {report_id, keep_id}


def test_event_date_allows_timezone_slack_but_not_far_future(api_client, ids) -> None:
    from datetime import timedelta

    owner = make_user(api_client, "Owner")

    def create(day: date):
        return api_client.post(
            f"{API}/reports",
            headers=owner,
            json={
                "type": "LOST",
                "title": "Keys",
                "description": "Lost keys",
                "category_id": ids[0],
                "location_id": ids[1],
                "event_date": day.isoformat(),
            },
        )

    assert create(date.today() + timedelta(days=1)).status_code == 201
    assert create(date.today() + timedelta(days=2)).status_code == 422


def test_validation_errors_are_json_and_do_not_echo_input(api_client) -> None:
    response = api_client.post(
        f"{API}/auth/register",
        json={"name": "A", "email": "a@example.com", "password": "alllettersnonumber"},
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["loc"] == ["body", "password"]
    assert "alllettersnonumber" not in response.text


def test_reports_flag_which_ones_are_mine(client, db_session, ids) -> None:
    owner = make_user(client, "Owner")
    other = make_user(client, "Other")
    make_report(client, owner, ids)
    mine = client.get(f"{API}/reports", headers=owner).json()["items"][0]
    theirs = client.get(f"{API}/reports", headers=other).json()["items"][0]
    anonymous = client.get(f"{API}/reports").json()["items"][0]
    assert mine["is_mine"] is True
    assert theirs["is_mine"] is False
    assert anonymous["is_mine"] is False
    detail = client.get(f"{API}/reports/{mine['id']}", headers=owner).json()
    assert detail["is_mine"] is True
