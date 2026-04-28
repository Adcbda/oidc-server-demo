# OIDC Demo Design

## Goal

Build a clear, runnable OIDC authorization login demo in Python with `uv`, separating the authorization server, resource server, and client app.

## Architecture

The project contains three independent FastAPI applications that share settings from `config.py`.

- `auth_server.py` owns user login, authorization code issuance, token issuance, OpenID discovery, JWKS, and userinfo.
- `resource_server.py` exposes a protected API and validates bearer access tokens from the authorization server.
- `client_app.py` starts the login flow, handles the callback, stores tokens in a signed session cookie, and calls the resource server.
- `oidc_core.py` contains small reusable helpers for authorization codes, JWT signing, JWT verification, and user lookup.

## Data Flow

1. The browser visits the client app and chooses login.
2. The client redirects to the authorization server `/authorize` endpoint with `response_type=code`, `client_id`, `redirect_uri`, `scope`, and `state`.
3. The authorization server shows a login form, checks a preset username and password, and redirects back with a one-time code.
4. The client exchanges the code at `/token` using HTTP Basic client authentication.
5. The authorization server returns an ID token and access token signed with the configured shared demo secret.
6. The client can call `/userinfo` or the resource server `/api/profile` with the access token.

## Configuration

`config.py` centralizes ports, issuers, client credentials, redirect URI, signing secret, scopes, and preset demo accounts.

## Error Handling

The demo returns OAuth-style errors for invalid clients, redirect URIs, scopes, codes, grant types, and expired or invalid tokens. Login failures return the login form with a short error.

## Testing

Tests cover the core behavior without needing to boot all three web servers: code generation and single use, token creation and verification, userinfo claims, and protected resource access with valid and invalid bearer tokens.

## Scope Notes

This is a development demo, not production identity infrastructure. It intentionally uses an in-memory code store and a symmetric demo signing secret so the flow stays readable.
