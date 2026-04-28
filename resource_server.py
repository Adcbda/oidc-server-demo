from typing import Annotated

from fastapi import FastAPI, Header, HTTPException

from config import RESOURCE_AUDIENCE
from oidc_core import verify_token


app = FastAPI(title="Demo Resource Server")


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    return authorization.removeprefix("Bearer ").strip()


@app.get("/api/public")
def public_resource() -> dict[str, str]:
    return {"message": "This public resource does not require a token."}


@app.get("/api/profile")
def protected_profile(
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    token = extract_bearer_token(authorization)
    try:
        claims = verify_token(
            token,
            audience=RESOURCE_AUDIENCE,
            token_type="access_token",
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid access token") from exc

    return {
        "resource": "protected profile",
        "subject": claims["sub"],
        "username": claims["username"],
        "client_id": claims["azp"],
        "scope": claims["scope"],
    }
