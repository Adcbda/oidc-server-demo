from dataclasses import dataclass
from datetime import timedelta


AUTH_SERVER_PORT = 8000
RESOURCE_SERVER_PORT = 8001
CLIENT_APP_PORT = 3000

AUTH_SERVER_BASE_URL = f"http://mylocalhost:{AUTH_SERVER_PORT}"
RESOURCE_SERVER_BASE_URL = f"http://mylocalhost:{RESOURCE_SERVER_PORT}"
CLIENT_APP_BASE_URL = f"http://localhost:{CLIENT_APP_PORT}"

ISSUER = AUTH_SERVER_BASE_URL
RESOURCE_AUDIENCE = "demo-resource-api"
SIGNING_ALGORITHM = "HS256"
SIGNING_KEY = "dev-only-oidc-demo-signing-secret-change-me"
KEY_ID = "demo-hs256-key"

ACCESS_TOKEN_TTL = timedelta(minutes=15)
ID_TOKEN_TTL = timedelta(minutes=15)
AUTH_CODE_TTL = timedelta(minutes=3)

SUPPORTED_SCOPES = {"openid", "profile", "email"}
DEFAULT_SCOPE = "openid profile email"


@dataclass(frozen=True)
class DemoUser:
    subject: str
    username: str
    password: str
    name: str
    email: str


@dataclass(frozen=True)
class OAuthClient:
    client_id: str
    client_secret: str
    redirect_uri: str
    name: str


USERS = {
    "alice": DemoUser(
        subject="user-alice-001",
        username="alice",
        password="alice123",
        name="Alice Zhang",
        email="alice@example.com",
    ),
    "bob": DemoUser(
        subject="user-bob-002",
        username="bob",
        password="bob123",
        name="Bob Li",
        email="bob@example.com",
    ),
}

CLIENTS = {
    # "demo-client": OAuthClient(
    #     client_id="demo-client",
    #     client_secret="demo-secret",
    #     redirect_uri=f"{CLIENT_APP_BASE_URL}/user/oauth2/oidc_python/callback",
    #     name="Demo OIDC Client",
    # ),
    "demo-client": OAuthClient(
        client_id="demo-client",
        client_secret="demo-secret",
        redirect_uri=f"{CLIENT_APP_BASE_URL}/oauth/oidc",
        name="Demo OIDC Client1",
    )
}
