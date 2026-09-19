from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.config.settings import AppSettings


def test_api_auth_leaves_health_public_when_enabled() -> None:
    app = create_app(AppSettings(_env_file=None, api_auth_enabled=True, api_auth_token="secret"))
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_api_auth_rejects_protected_route_without_token() -> None:
    app = create_app(AppSettings(_env_file=None, api_auth_enabled=True, api_auth_token="secret"))
    client = TestClient(app)

    response = client.get("/memory/session/status")

    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}


def test_api_auth_accepts_bearer_token_for_protected_route() -> None:
    app = create_app(AppSettings(_env_file=None, api_auth_enabled=True, api_auth_token="secret"))
    client = TestClient(app)

    response = client.get(
        "/memory/session/status",
        headers={"Authorization": "Bearer secret"},
    )

    assert response.status_code != 401
