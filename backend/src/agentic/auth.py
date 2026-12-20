"""Google OAuth sign-in, signed-in sessions, and request authentication.

Authentication is opt-in. When ``auth_enabled`` is true, every API route other
than health, the OAuth endpoints, and the inbound webhook endpoints requires a
valid session cookie or a static bearer token. Local-first installs that leave
it off keep their trusted-network behavior.

Sessions are opaque random tokens stored as SHA-256 hashes in the database, and
the browser carries one in an HttpOnly, SameSite=Lax cookie. OAuth uses the
authorization-code flow with PKCE; the state cookie and a server-side state row
must both match, so a callback from another browser cannot sign a user in.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import structlog
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlmodel import Session, col, select

from .config import settings
from .db import engine
from .models.auth import AuthOAuthState, AuthSession
from .models.base import utcnow

log = structlog.get_logger(__name__)

SESSION_COOKIE = "agentic_session"
OAUTH_STATE_COOKIE = "agentic_oauth_state"
OAUTH_STATE_TTL = timedelta(minutes=10)

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class OAuthError(RuntimeError):
    """Google's OAuth or userinfo endpoint failed or answered unexpectedly."""


@dataclass(frozen=True)
class AuthIdentity:
    email: str = ""
    name: str = ""
    picture_url: str = ""
    method: str = "session"


@dataclass(frozen=True)
class PendingOAuth:
    code_verifier: str
    next_path: str


# --- configuration ---------------------------------------------------------


def auth_enabled() -> bool:
    return bool(settings.auth_enabled)


def allowed_emails() -> set[str]:
    return {entry.strip().lower() for entry in settings.auth_allowed_emails.split(",") if entry.strip()}


def missing_auth_config() -> list[str]:
    """Environment variables auth still needs before it can serve sign-ins."""
    missing: list[str] = []
    if not settings.google_client_id.strip():
        missing.append("AGENTIC_GOOGLE_CLIENT_ID")
    if not settings.google_client_secret.strip():
        missing.append("AGENTIC_GOOGLE_CLIENT_SECRET")
    if not allowed_emails():
        missing.append("AGENTIC_AUTH_ALLOWED_EMAILS")
    return missing


def auth_configured() -> bool:
    return not missing_auth_config()


# --- sessions --------------------------------------------------------------


def _hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _is_expired(value: datetime, now: datetime | None = None) -> bool:
    return _as_utc(value) <= (now or utcnow())


def create_session(
    session: Session,
    *,
    email: str,
    name: str = "",
    picture_url: str = "",
) -> tuple[str, AuthSession]:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    days = max(1, settings.auth_session_ttl_days)
    row = AuthSession(
        token_hash=_hash_token(token),
        email=email.strip().lower(),
        name=name.strip(),
        picture_url=picture_url.strip(),
        created_at=now,
        expires_at=now + timedelta(days=days),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return token, row


def resolve_session(session: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    row = session.exec(select(AuthSession).where(col(AuthSession.token_hash) == _hash_token(token))).first()
    if row is None:
        return None
    if _is_expired(row.expires_at):
        session.delete(row)
        session.commit()
        return None
    return row


def revoke_session(session: Session, token: str | None) -> None:
    if not token:
        return
    row = session.exec(select(AuthSession).where(col(AuthSession.token_hash) == _hash_token(token))).first()
    if row is not None:
        session.delete(row)
        session.commit()


# --- OAuth state -----------------------------------------------------------


def create_oauth_state(session: Session, next_path: str) -> tuple[str, AuthOAuthState]:
    state = secrets.token_urlsafe(32)
    now = utcnow()
    row = AuthOAuthState(
        id=_hash_token(state),
        code_verifier=secrets.token_urlsafe(64),
        next_path=next_path,
        created_at=now,
        expires_at=now + OAUTH_STATE_TTL,
    )
    session.add(row)
    session.commit()
    return state, row


def consume_oauth_state(session: Session, state: str | None) -> PendingOAuth | None:
    if not state:
        return None
    row = session.get(AuthOAuthState, _hash_token(state))
    if row is None:
        return None
    pending = PendingOAuth(code_verifier=row.code_verifier, next_path=row.next_path)
    expired = _is_expired(row.expires_at)
    session.delete(row)
    session.commit()
    return None if expired else pending


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def authorize_url(*, client_id: str, redirect_uri: str, state: str, code_challenge: str) -> str:
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return f"{GOOGLE_AUTHORIZE_URL}?{query}"


async def exchange_code(*, code: str, code_verifier: str, redirect_uri: str) -> str:
    payload = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.auth_http_timeout) as client:
            response = await client.post(GOOGLE_TOKEN_URL, data=payload)
    except httpx.HTTPError as exc:
        raise OAuthError(f"could not reach Google's token endpoint: {exc}") from exc
    if response.status_code >= 400:
        raise OAuthError(f"Google's token endpoint answered {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise OAuthError("Google's token endpoint returned invalid JSON") from exc
    access_token = data.get("access_token") if isinstance(data, dict) else None
    if not access_token:
        raise OAuthError("Google's token response carried no access token")
    return str(access_token)


async def fetch_userinfo(access_token: str) -> dict[str, object]:
    try:
        async with httpx.AsyncClient(timeout=settings.auth_http_timeout) as client:
            response = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
    except httpx.HTTPError as exc:
        raise OAuthError(f"could not reach Google's userinfo endpoint: {exc}") from exc
    if response.status_code >= 400:
        raise OAuthError(f"Google's userinfo endpoint answered {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise OAuthError("Google's userinfo endpoint returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise OAuthError("Google's userinfo endpoint returned a non-object")
    return data


def profile_email(profile: dict[str, object]) -> str | None:
    """The verified email in a Google profile, or None when absent/unverified."""
    email = profile.get("email")
    verified = profile.get("email_verified")
    if not isinstance(email, str) or not email.strip():
        return None
    if verified not in (True, "true", "True"):
        return None
    return email.strip().lower()


# --- request helpers -------------------------------------------------------


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("x-agentic-token", "").strip()


def _matches(presented: str, expected: str) -> bool:
    if not presented or not expected:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))


def _identity_for_request(request: Request) -> AuthIdentity | None:
    bearer = _bearer_token(request)
    if bearer and _matches(bearer, settings.auth_api_token):
        return AuthIdentity(name="API token", method="token")
    if bearer and request.url.path == "/rpc" and _matches(bearer, settings.rpc_token):
        return AuthIdentity(name="RPC token", method="token")
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    with Session(engine) as session:
        row = resolve_session(session, token)
        if row is None:
            return None
        return AuthIdentity(email=row.email, name=row.name, picture_url=row.picture_url)


def request_identity(request: Request) -> AuthIdentity | None:
    identity = getattr(request.state, "auth_identity", None)
    if identity is not None:
        return identity
    stored = getattr(request.state, "auth_user", None)
    if stored:
        return AuthIdentity(**stored)
    return None


def secure_cookies(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or forwarded == "https"


def set_session_cookie(response, request: Request, token: str) -> None:
    max_age = max(1, settings.auth_session_ttl_days) * 86400
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=secure_cookies(request),
        path="/",
    )


def clear_session_cookie(response, request: Request) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        samesite="lax",
        secure=secure_cookies(request),
        path="/",
    )


def set_oauth_state_cookie(response, request: Request, state: str) -> None:
    response.set_cookie(
        OAUTH_STATE_COOKIE,
        state,
        max_age=int(OAUTH_STATE_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=secure_cookies(request),
        path="/api/auth",
    )


def clear_oauth_state_cookie(response, request: Request) -> None:
    response.delete_cookie(
        OAUTH_STATE_COOKIE,
        httponly=True,
        samesite="lax",
        secure=secure_cookies(request),
        path="/api/auth",
    )


# --- middleware ------------------------------------------------------------


_PUBLIC_PREFIXES = ("/api/hooks/",)
_PUBLIC_PATHS = frozenset(
    {
        "/api/health",
        "/api/auth/status",
        "/api/auth/login",
        "/api/auth/callback",
        "/api/auth/logout",
    }
)
_PROTECTED_PREFIXES = ("/api/", "/docs", "/saq")
_PROTECTED_PATHS = frozenset({"/rpc", "/openapi.json", "/redoc"})


def is_protected_path(path: str, method: str) -> bool:
    """Whether the request needs authentication when auth is enabled."""
    if method == "OPTIONS":
        return False
    if path in _PUBLIC_PATHS or path.startswith(_PUBLIC_PREFIXES):
        return False
    return path in _PROTECTED_PATHS or path.startswith(_PROTECTED_PREFIXES)


class AuthMiddleware:
    """Require a signed-in session (or bearer token) on protected routes."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        if not auth_enabled():
            await self.app(scope, receive, send)
            return

        identity = _identity_for_request(request)
        state = scope.setdefault("state", {})
        state["auth_user"] = (
            {
                "email": identity.email,
                "name": identity.name,
                "picture_url": identity.picture_url,
                "method": identity.method,
            }
            if identity is not None
            else None
        )

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        if not is_protected_path(path, method):
            await self.app(scope, receive, send)
            return

        if identity is not None:
            await self.app(scope, receive, send)
            return

        missing = missing_auth_config()
        if missing:
            log.warning("authentication enabled but not configured", missing=missing)
            response = JSONResponse(
                status_code=503,
                content={"detail": "Authentication is enabled but not configured; set " + ", ".join(missing)},
            )
        else:
            response = JSONResponse(
                status_code=401,
                content={"detail": "Authentication required"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        await response(scope, receive, send)
