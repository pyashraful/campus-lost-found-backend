from fastapi.testclient import TestClient

from app.db.session import get_db
from app.main import app


class HealthySession:
    def execute(self, _query: object) -> None:
        return None

    def close(self) -> None:
        return None


def test_health(client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: HealthySession()
    try:
        response = client.get("/api/v1/health")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


# def test_unknown_route_uses_standard_error_shape(client: TestClient) -> None:
#     response = client.get("/api/v1/does-not-exist")

#     assert response.status_code == 404
#     assert response.json()["error"]["code"] == "HTTP_ERROR"
#     assert set(response.json()["error"]) == {"code", "message", "details"}
