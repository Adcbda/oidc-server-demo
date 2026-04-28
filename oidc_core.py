from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from config import (
    ACCESS_TOKEN_TTL,
    ID_TOKEN_TTL,
    ISSUER,
    KEY_ID,
    RESOURCE_AUDIENCE,
    SIGNING_ALGORITHM,
    SIGNING_KEY,
    DemoUser,
)


@dataclass(frozen=True)
class AuthorizationCode:
    username: str
    client_id: str
    redirect_uri: str
    scope: str
    expires_at: datetime
    nonce: str | None = None


class AuthorizationCodeStore:
    def __init__(self) -> None:
        self._codes: dict[str, AuthorizationCode] = {}

    def issue(
        self,
        *,
        username: str,
        client_id: str,
        redirect_uri: str,
        scope: str,
        ttl: timedelta,
        nonce: str | None = None,
    ) -> str:
        code = secrets.token_urlsafe(32)
        self._codes[code] = AuthorizationCode(
            username=username,
            client_id=client_id,
            redirect_uri=redirect_uri,
            scope=scope,
            expires_at=datetime.now(UTC) + ttl,
            nonce=nonce,
        )
        return code

    def consume(
        self,
        *,
        code: str,
        client_id: str,
        redirect_uri: str,
    ) -> AuthorizationCode | None:
        auth_code = self._codes.pop(code, None)
        if auth_code is None:
            return None
        if auth_code.expires_at < datetime.now(UTC):
            return None
        if auth_code.client_id != client_id:
            return None
        if auth_code.redirect_uri != redirect_uri:
            return None
        return auth_code


def now_timestamp() -> int:
    return int(datetime.now(UTC).timestamp())


def _encode_token(claims: dict[str, Any]) -> str:
    return jwt.encode(
        claims,
        SIGNING_KEY,
        algorithm=SIGNING_ALGORITHM,
        headers={"kid": KEY_ID, "typ": "JWT"},
    )


def create_access_token(
    *,
    username: str,
    user: DemoUser,
    client_id: str,
    scope: str,
) -> str:
    issued_at = now_timestamp()
    return _encode_token(
        {
            "iss": ISSUER,
            "sub": user.subject,
            "aud": RESOURCE_AUDIENCE,
            "azp": client_id,
            "iat": issued_at,
            "exp": issued_at + int(ACCESS_TOKEN_TTL.total_seconds()),
            "username": username,
            "scope": scope,
            "token_type": "access_token",
        }
    )


def create_id_token(
    *,
    username: str,
    user: DemoUser,
    client_id: str,
    nonce: str | None,
) -> str:
    issued_at = now_timestamp()
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "sub": user.subject,
        "aud": client_id,
        "iat": issued_at,
        "exp": issued_at + int(ID_TOKEN_TTL.total_seconds()),
        "username": username,
        "name": user.name,
        "email": user.email,
        "token_type": "id_token",
    }
    if nonce:
        claims["nonce"] = nonce
    return _encode_token(claims)


def verify_token(token: str, *, audience: str, token_type: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(
            token,
            SIGNING_KEY,
            algorithms=[SIGNING_ALGORITHM],
            audience=audience,
            issuer=ISSUER,
        )
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid token") from exc

    if claims.get("token_type") != token_type:
        raise ValueError("Unexpected token type")
    return claims


def userinfo_claims(user: DemoUser, *, scope: str) -> dict[str, str]:
    scopes = set(scope.split())
    claims = {"sub": user.subject}
    if "profile" in scopes:
        claims["name"] = user.name
    if "email" in scopes:
        claims["email"] = user.email
    return claims
