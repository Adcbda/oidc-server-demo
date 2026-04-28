from fastapi.testclient import TestClient

from config import USERS
from oidc_core import create_access_token
from resource_server import app


client = TestClient(app)


def test_public_endpoint_does_not_require_token():
    response = client.get("/api/public")

    assert response.status_code == 200
    assert response.json() == {"message": "This public resource does not require a token."}


def test_profile_requires_bearer_token():
    response = client.get("/api/profile")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing bearer token"


def test_profile_rejects_invalid_bearer_token():
    response = client.get(
        "/api/profile",
        headers={"Authorization": "Bearer not-a-real-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid access token"


def test_profile_returns_claims_for_valid_access_token():
    token = create_access_token(
        username="alice",
        user=USERS["alice"],
        client_id="demo-client",
        scope="openid profile email",
    )

    response = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "resource": "protected profile",
        "subject": "user-alice-001",
        "username": "alice",
        "client_id": "demo-client",
        "scope": "openid profile email",
    }
