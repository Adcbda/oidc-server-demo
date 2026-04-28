from datetime import timedelta

import pytest

from config import CLIENTS, ISSUER, RESOURCE_AUDIENCE, USERS
from oidc_core import (
    AuthorizationCodeStore,
    create_access_token,
    create_id_token,
    userinfo_claims,
    verify_token,
)


def test_authorization_code_can_only_be_consumed_once():
    store = AuthorizationCodeStore()
    code = store.issue(
        username="alice",
        client_id="demo-client",
        redirect_uri="http://localhost:9000/callback",
        scope="openid profile email",
        ttl=timedelta(minutes=5),
    )

    first = store.consume(
        code=code,
        client_id="demo-client",
        redirect_uri="http://localhost:9000/callback",
    )
    second = store.consume(
        code=code,
        client_id="demo-client",
        redirect_uri="http://localhost:9000/callback",
    )

    assert first is not None
    assert first.username == "alice"
    assert first.scope == "openid profile email"
    assert second is None


def test_authorization_code_rejects_mismatched_client_or_redirect_uri():
    store = AuthorizationCodeStore()
    code = store.issue(
        username="alice",
        client_id="demo-client",
        redirect_uri="http://localhost:9000/callback",
        scope="openid",
        ttl=timedelta(minutes=5),
    )

    assert (
        store.consume(
            code=code,
            client_id="other-client",
            redirect_uri="http://localhost:9000/callback",
        )
        is None
    )
    assert (
        store.consume(
            code=code,
            client_id="demo-client",
            redirect_uri="http://localhost:9999/callback",
        )
        is None
    )


def test_access_token_round_trip_contains_expected_claims():
    user = USERS["alice"]

    token = create_access_token(
        username="alice",
        user=user,
        client_id="demo-client",
        scope="openid profile email",
    )
    claims = verify_token(token, audience=RESOURCE_AUDIENCE, token_type="access_token")

    assert claims["iss"] == ISSUER
    assert claims["sub"] == user.subject
    assert claims["aud"] == RESOURCE_AUDIENCE
    assert claims["azp"] == "demo-client"
    assert claims["scope"] == "openid profile email"
    assert claims["token_type"] == "access_token"


def test_id_token_round_trip_contains_nonce_and_client_audience():
    user = USERS["bob"]

    token = create_id_token(
        username="bob",
        user=user,
        client_id="demo-client",
        nonce="nonce-123",
    )
    claims = verify_token(token, audience="demo-client", token_type="id_token")

    assert claims["sub"] == user.subject
    assert claims["aud"] == "demo-client"
    assert claims["nonce"] == "nonce-123"
    assert claims["name"] == "Bob Li"
    assert claims["email"] == "bob@example.com"
    assert claims["token_type"] == "id_token"


def test_verify_token_rejects_wrong_token_type():
    user = USERS["alice"]
    token = create_access_token(
        username="alice",
        user=user,
        client_id=next(iter(CLIENTS)),
        scope="openid profile",
    )

    with pytest.raises(ValueError, match="Unexpected token type"):
        verify_token(token, audience=RESOURCE_AUDIENCE, token_type="id_token")


def test_userinfo_claims_follow_requested_scopes():
    user = USERS["alice"]

    profile_only = userinfo_claims(user, scope="openid profile")
    with_email = userinfo_claims(user, scope="openid profile email")

    assert profile_only == {"sub": user.subject, "name": "Alice Zhang"}
    assert with_email == {
        "sub": user.subject,
        "name": "Alice Zhang",
        "email": "alice@example.com",
    }
