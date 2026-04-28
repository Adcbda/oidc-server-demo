from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from auth_server import app
from config import CLIENTS, DEFAULT_SCOPE, RESOURCE_AUDIENCE
from oidc_core import verify_token


client = TestClient(app)
oauth_client = CLIENTS["demo-client"]


def test_discovery_document_points_to_oidc_endpoints():
    response = client.get("/.well-known/openid-configuration")

    assert response.status_code == 200
    body = response.json()
    assert body["issuer"] == "http://mylocalhost:8000"
    assert body["authorization_endpoint"] == "http://mylocalhost:8000/authorize"
    assert body["token_endpoint"] == "http://mylocalhost:8000/token"
    assert body["userinfo_endpoint"] == "http://mylocalhost:8000/userinfo"
    # Verify both client authentication methods are supported
    assert "client_secret_basic" in body["token_endpoint_auth_methods_supported"]
    assert "client_secret_post" in body["token_endpoint_auth_methods_supported"]


def test_authorization_code_token_and_userinfo_flow():
    authorize_response = client.post(
        "/authorize",
        data={
            "client_id": oauth_client.client_id,
            "redirect_uri": oauth_client.redirect_uri,
            "response_type": "code",
            "scope": DEFAULT_SCOPE,
            "state": "state-123",
            "nonce": "nonce-123",
            "username": "alice",
            "password": "alice123",
        },
        follow_redirects=False,
    )

    assert authorize_response.status_code == 303
    location = authorize_response.headers["location"]
    parsed = urlparse(location)
    query = parse_qs(parsed.query)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == oauth_client.redirect_uri
    assert query["state"] == ["state-123"]
    code = query["code"][0]

    token_response = client.post(
        "/token",
        auth=(oauth_client.client_id, oauth_client.client_secret),
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": oauth_client.redirect_uri,
        },
    )

    assert token_response.status_code == 200
    token_body = token_response.json()
    assert token_body["token_type"] == "Bearer"
    access_claims = verify_token(
        token_body["access_token"],
        audience=RESOURCE_AUDIENCE,
        token_type="access_token",
    )
    id_claims = verify_token(
        token_body["id_token"],
        audience=oauth_client.client_id,
        token_type="id_token",
    )
    assert access_claims["username"] == "alice"
    assert id_claims["nonce"] == "nonce-123"

    userinfo_response = client.get(
        "/userinfo",
        headers={"Authorization": f"Bearer {token_body['access_token']}"},
    )

    assert userinfo_response.status_code == 200
    assert userinfo_response.json() == {
        "sub": "user-alice-001",
        "name": "Alice Zhang",
        "email": "alice@example.com",
    }


def test_authorization_code_cannot_be_exchanged_twice():
    authorize_response = client.post(
        "/authorize",
        data={
            "client_id": oauth_client.client_id,
            "redirect_uri": oauth_client.redirect_uri,
            "response_type": "code",
            "scope": DEFAULT_SCOPE,
            "state": "",
            "nonce": "",
            "username": "bob",
            "password": "bob123",
        },
        follow_redirects=False,
    )
    code = parse_qs(urlparse(authorize_response.headers["location"]).query)["code"][0]
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": oauth_client.redirect_uri,
    }

    first = client.post(
        "/token",
        auth=(oauth_client.client_id, oauth_client.client_secret),
        data=data,
    )
    second = client.post(
        "/token",
        auth=(oauth_client.client_id, oauth_client.client_secret),
        data=data,
    )

    assert first.status_code == 200
    assert second.status_code == 400
    assert second.json()["detail"] == "invalid_grant"


def test_token_endpoint_supports_client_secret_post():
    """Test that /token endpoint accepts client credentials in POST body."""
    authorize_response = client.post(
        "/authorize",
        data={
            "client_id": oauth_client.client_id,
            "redirect_uri": oauth_client.redirect_uri,
            "response_type": "code",
            "scope": DEFAULT_SCOPE,
            "state": "",
            "nonce": "",
            "username": "alice",
            "password": "alice123",
        },
        follow_redirects=False,
    )
    code = parse_qs(urlparse(authorize_response.headers["location"]).query)["code"][0]

    # Use client_secret_post method: credentials in POST body, not HTTP Basic
    token_response = client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": oauth_client.redirect_uri,
            "client_id": oauth_client.client_id,
            "client_secret": oauth_client.client_secret,
        },
    )

    assert token_response.status_code == 200
    token_body = token_response.json()
    assert token_body["token_type"] == "Bearer"

    access_claims = verify_token(
        token_body["access_token"],
        audience=RESOURCE_AUDIENCE,
        token_type="access_token",
    )
    assert access_claims["username"] == "alice"
