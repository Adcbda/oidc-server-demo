from __future__ import annotations

import base64
import html
from typing import Annotated
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from config import (
    AUTH_CODE_TTL,
    AUTH_SERVER_BASE_URL,
    CLIENTS,
    DEFAULT_SCOPE,
    KEY_ID,
    RESOURCE_AUDIENCE,
    SIGNING_ALGORITHM,
    SIGNING_KEY,
    SUPPORTED_SCOPES,
    USERS,
)
from oidc_core import (
    AuthorizationCodeStore,
    create_access_token,
    create_id_token,
    userinfo_claims,
    verify_token,
)


app = FastAPI(title="Demo OIDC Authorization Server")
security = HTTPBasic(auto_error=False)
code_store = AuthorizationCodeStore()


def validate_scope(scope: str) -> str:
    scopes = scope.split()
    if "openid" not in scopes:
        raise HTTPException(status_code=400, detail="scope must include openid")
    if unsupported := set(scopes) - SUPPORTED_SCOPES:
        raise HTTPException(
            status_code=400,
            detail=f"unsupported scopes: {', '.join(sorted(unsupported))}",
        )
    return " ".join(scopes)


def validate_authorize_request(
    *,
    client_id: str,
    redirect_uri: str,
    response_type: str,
    scope: str,
) -> None:
    client = CLIENTS.get(client_id)
    if client is None:
        raise HTTPException(status_code=400, detail="unknown client_id")
    if client.redirect_uri != redirect_uri:
        raise HTTPException(status_code=400, detail="invalid redirect_uri")
    if response_type != "code":
        raise HTTPException(status_code=400, detail="unsupported response_type")
    validate_scope(scope)


def oauth_redirect(redirect_uri: str, **params: str) -> RedirectResponse:
    separator = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(
        f"{redirect_uri}{separator}{urlencode(params)}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def login_page(
    *,
    client_id: str,
    redirect_uri: str,
    response_type: str,
    scope: str,
    state: str | None,
    nonce: str | None,
    error: str | None = None,
) -> HTMLResponse:
    error_html = f"<p class='error'>{html.escape(error)}</p>" if error else ""
    return HTMLResponse(
        f"""
        <!doctype html>
        <html lang="zh-CN">
        <head>
          <meta charset="utf-8">
          <title>Demo OIDC Login</title>
          <style>
            body {{ font-family: system-ui, sans-serif; max-width: 520px; margin: 48px auto; }}
            label {{ display: block; margin: 14px 0 6px; }}
            input {{ width: 100%; padding: 10px; box-sizing: border-box; }}
            button {{ margin-top: 18px; padding: 10px 14px; }}
            .error {{ color: #b00020; }}
            .hint {{ color: #555; font-size: 14px; }}
          </style>
        </head>
        <body>
          <h1>OIDC 授权服务器登录</h1>
          <p class="hint">演示账号：alice / alice123，bob / bob123</p>
          {error_html}
          <form method="post" action="/authorize">
            <input type="hidden" name="client_id" value="{html.escape(client_id)}">
            <input type="hidden" name="redirect_uri" value="{html.escape(redirect_uri)}">
            <input type="hidden" name="response_type" value="{html.escape(response_type)}">
            <input type="hidden" name="scope" value="{html.escape(scope)}">
            <input type="hidden" name="state" value="{html.escape(state or '')}">
            <input type="hidden" name="nonce" value="{html.escape(nonce or '')}">
            <label for="username">用户名</label>
            <input id="username" name="username" autocomplete="username" autofocus>
            <label for="password">密码</label>
            <input id="password" name="password" type="password" autocomplete="current-password">
            <button type="submit">授权登录</button>
          </form>
        </body>
        </html>
        """
    )


def authenticate_client_basic(
    credentials: Annotated[HTTPBasicCredentials | None, Depends(security)],
) -> str | None:
    """
    Authenticate client using client_secret_basic (HTTP Basic Auth).
    Returns client_id if successful, None if Basic Auth not provided.
    """
    if credentials is None:
        return None

    client = CLIENTS.get(credentials.username)
    if client is None or client.client_secret != credentials.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_client",
            headers={"WWW-Authenticate": "Basic"},
        )
    return client.client_id


def jwk_secret() -> dict[str, str]:
    encoded = base64.urlsafe_b64encode(SIGNING_KEY.encode()).decode().rstrip("=")
    return {
        "kty": "oct",
        "kid": KEY_ID,
        "alg": SIGNING_ALGORITHM,
        "use": "sig",
        "k": encoded,
    }


@app.get("/.well-known/openid-configuration")
def discovery() -> dict[str, object]:
    return {
        "issuer": AUTH_SERVER_BASE_URL,
        "authorization_endpoint": f"{AUTH_SERVER_BASE_URL}/authorize",
        "token_endpoint": f"{AUTH_SERVER_BASE_URL}/token",
        "userinfo_endpoint": f"{AUTH_SERVER_BASE_URL}/userinfo",
        "jwks_uri": f"{AUTH_SERVER_BASE_URL}/jwks.json",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": [SIGNING_ALGORITHM],
        "scopes_supported": sorted(SUPPORTED_SCOPES),
        "token_endpoint_auth_methods_supported": [
            "client_secret_basic",
            "client_secret_post",
        ],
    }


@app.get("/jwks.json")
def jwks() -> dict[str, list[dict[str, str]]]:
    return {"keys": [jwk_secret()]}


@app.get("/authorize")
def authorize_form(
    client_id: str,
    redirect_uri: str,
    response_type: str = "code",
    scope: str = DEFAULT_SCOPE,
    state: str | None = None,
    nonce: str | None = None,
) -> HTMLResponse:
    validate_authorize_request(
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        scope=scope,
    )
    return login_page(
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        scope=scope,
        state=state,
        nonce=nonce,
    )


@app.post("/authorize", response_model=None)
def authorize_submit(
    client_id: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    response_type: Annotated[str, Form()],
    scope: Annotated[str, Form()],
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    state: Annotated[str | None, Form()] = None,
    nonce: Annotated[str | None, Form()] = None,
):
    validate_authorize_request(
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        scope=scope,
    )
    user = USERS.get(username)
    if user is None or user.password != password:
        return login_page(
            client_id=client_id,
            redirect_uri=redirect_uri,
            response_type=response_type,
            scope=scope,
            state=state,
            nonce=nonce,
            error="用户名或密码错误",
        )

    code = code_store.issue(
        username=username,
        client_id=client_id,
        redirect_uri=redirect_uri,
        scope=validate_scope(scope),
        ttl=AUTH_CODE_TTL,
        nonce=nonce or None,
    )
    params = {"code": code}
    if state:
        params["state"] = state
    return oauth_redirect(redirect_uri, **params)


@app.post("/token")
async def token(
    request: Request,
    client_id_basic: Annotated[str | None, Depends(authenticate_client_basic)] = None,
) -> JSONResponse:
    """
    Token endpoint supporting both client_secret_basic and client_secret_post.

    OAuth 2.0 client authentication methods:
    - client_secret_basic: client_id from HTTP Basic Auth (Authorization header)
    - client_secret_post: client_id and client_secret from POST body
    """
    # Parse form data
    form_data = await request.form()
    grant_type = form_data.get("grant_type")
    code = form_data.get("code")
    redirect_uri = form_data.get("redirect_uri")

    # Determine which authentication method was used
    client_id = None

    # Method 1: client_secret_basic (HTTP Basic Auth)
    if client_id_basic is not None:
        client_id = client_id_basic

    # Method 2: client_secret_post (credentials in POST body)
    elif "client_id" in form_data and "client_secret" in form_data:
        client_id_post = form_data["client_id"]
        client_secret_post = form_data["client_secret"]
        client = CLIENTS.get(client_id_post)
        if client is None or client.client_secret != client_secret_post:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="invalid_client",
                headers={"WWW-Authenticate": "Basic"},
            )
        client_id = client.client_id

    # No valid authentication provided
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_client",
            headers={"WWW-Authenticate": "Basic"},
        )

    print(client_id, grant_type, code, redirect_uri)
    if grant_type != "authorization_code":
        raise HTTPException(status_code=400, detail="unsupported_grant_type")

    auth_code = code_store.consume(
        code=code,
        client_id=client_id,
        redirect_uri=redirect_uri,
    )
    if auth_code is None:
        raise HTTPException(status_code=400, detail="invalid_grant")

    user = USERS[auth_code.username]
    access_token = create_access_token(
        username=auth_code.username,
        user=user,
        client_id=client_id,
        scope=auth_code.scope,
    )
    id_token = create_id_token(
        username=auth_code.username,
        user=user,
        client_id=client_id,
        nonce=auth_code.nonce,
    )
    return JSONResponse(
        {
            "access_token": access_token,
            "id_token": id_token,
            "token_type": "Bearer",
            "expires_in": 900,
            "scope": auth_code.scope,
        }
    )


@app.get("/userinfo")
def userinfo(request: Request) -> dict[str, str]:
    authorization = request.headers.get("authorization")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")

    try:
        claims = verify_token(
            authorization.removeprefix("Bearer ").strip(),
            audience=RESOURCE_AUDIENCE,
            token_type="access_token",
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="invalid access token") from exc

    user = USERS[claims["username"]]
    return userinfo_claims(user, scope=claims["scope"])
