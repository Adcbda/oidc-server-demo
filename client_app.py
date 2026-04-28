from __future__ import annotations

import html
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from config import (
    AUTH_SERVER_BASE_URL,
    CLIENTS,
    CLIENT_APP_BASE_URL,
    DEFAULT_SCOPE,
    RESOURCE_SERVER_BASE_URL,
)
from oidc_core import verify_token


app = FastAPI(title="Demo OIDC Client")
app.add_middleware(
    SessionMiddleware,
    secret_key="dev-only-client-session-secret",
    same_site="lax",
    https_only=False,
)

CLIENT = CLIENTS["demo-client"]


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"""
        <!doctype html>
        <html lang="zh-CN">
        <head>
          <meta charset="utf-8">
          <title>{html.escape(title)}</title>
          <style>
            body {{ font-family: system-ui, sans-serif; max-width: 760px; margin: 48px auto; line-height: 1.5; }}
            a, button {{ display: inline-block; margin: 8px 12px 8px 0; }}
            pre {{ background: #f6f8fa; padding: 16px; overflow: auto; }}
          </style>
        </head>
        <body>{body}</body>
        </html>
        """
    )


@app.get("/")
def index(request: Request) -> HTMLResponse:
    id_claims = request.session.get("id_claims")
    if id_claims:
        body = f"""
        <h1>OIDC 客户端</h1>
        <p>已登录：{html.escape(id_claims["name"])} ({html.escape(id_claims["email"])})</p>
        <p><a href="/me">查看资源服务器数据</a><a href="/logout">退出登录</a></p>
        """
    else:
        body = """
        <h1>OIDC 客户端</h1>
        <p>这是独立客户端应用，会跳转到授权服务器完成登录。</p>
        <p><a href="/login">使用 OIDC 登录</a></p>
        """
    return page("OIDC Client", body)


@app.get("/login")
def login(request: Request) -> RedirectResponse:
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    request.session["state"] = state
    request.session["nonce"] = nonce
    params = {
        "response_type": "code",
        "client_id": CLIENT.client_id,
        "redirect_uri": CLIENT.redirect_uri,
        "scope": DEFAULT_SCOPE,
        "state": state,
        "nonce": nonce,
    }
    return RedirectResponse(f"{AUTH_SERVER_BASE_URL}/authorize?{urlencode(params)}")


@app.get("/callback")
def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if error:
        raise HTTPException(status_code=400, detail=error)
    if not code:
        raise HTTPException(status_code=400, detail="missing authorization code")
    if state != request.session.get("state"):
        raise HTTPException(status_code=400, detail="invalid state")

    response = httpx.post(
        f"{AUTH_SERVER_BASE_URL}/token",
        auth=(CLIENT.client_id, CLIENT.client_secret),
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": CLIENT.redirect_uri,
        },
        timeout=10,
        trust_env=False,
    )
    if response.status_code != 200:
        raise HTTPException(status_code=400, detail=response.text)

    token_response = response.json()
    id_claims = verify_token(
        token_response["id_token"],
        audience=CLIENT.client_id,
        token_type="id_token",
    )
    if id_claims.get("nonce") != request.session.get("nonce"):
        raise HTTPException(status_code=400, detail="invalid nonce")

    request.session["access_token"] = token_response["access_token"]
    request.session["id_token"] = token_response["id_token"]
    request.session["id_claims"] = id_claims
    request.session.pop("state", None)
    request.session.pop("nonce", None)
    return RedirectResponse("/")


@app.get("/me", response_model=None)
def me(request: Request):
    access_token = request.session.get("access_token")
    if not access_token:
        return RedirectResponse("/login")

    headers = {"Authorization": f"Bearer {access_token}"}
    resource_response = httpx.get(
        f"{RESOURCE_SERVER_BASE_URL}/api/profile",
        headers=headers,
        timeout=10,
        trust_env=False,
    )
    userinfo_response = httpx.get(
        f"{AUTH_SERVER_BASE_URL}/userinfo",
        headers=headers,
        timeout=10,
        trust_env=False,
    )
    body = f"""
    <h1>登录结果</h1>
    <p><a href="/">返回首页</a><a href="/logout">退出登录</a></p>
    <h2>ID Token Claims</h2>
    <pre>{html.escape(str(request.session.get("id_claims")))}</pre>
    <h2>Resource Server /api/profile</h2>
    <pre>{html.escape(resource_response.text)}</pre>
    <h2>Authorization Server /userinfo</h2>
    <pre>{html.escape(userinfo_response.text)}</pre>
    """
    return page("OIDC Client - Me", body)


@app.get("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/")
