"""OAuth sign-in endpoints (Google) and session status/logout."""

from __future__ import annotations

import hmac

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from ..auth import (
    OAUTH_STATE_COOKIE,
    SESSION_COOKIE,
    OAuthError,
    allowed_emails,
    auth_configured,
    auth_enabled,
    authorize_url,
    clear_oauth_state_cookie,
    clear_session_cookie,
    consume_oauth_state,
    create_oauth_state,
    create_session,
    exchange_code,
    fetch_userinfo,
    missing_auth_config,
    pkce_challenge,
    profile_email,
    request_identity,
    revoke_session,
    set_oauth_state_cookie,
    set_session_cookie,
)
from ..config import settings
from ..db import get_session
from ..schemas.auth import AuthStatusRead, AuthUserRead

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _safe_next(value: str | None) -> str:
    """Only local absolute paths are valid post-login destinations."""
    path = (value or "/").strip()
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


def _login_error_redirect(code: str) -> RedirectResponse:
    return RedirectResponse(url=f"/?auth_error={code}", status_code=302)


def _callback_url(request: Request) -> str:
    configured = settings.auth_redirect_url.strip()
    if configured:
        return configured
    return str(request.url_for("auth_callback"))


@router.get("/status", response_model=AuthStatusRead)
def auth_status(request: Request) -> AuthStatusRead:
    enabled = auth_enabled()
    configured = auth_configured()
    if not enabled:
        return AuthStatusRead(auth_enabled=False, configured=configured, authenticated=True, missing=[])
    identity = request_identity(request)
    missing = missing_auth_config()
    if identity is None:
        return AuthStatusRead(auth_enabled=True, configured=configured, authenticated=False, missing=missing)
    user = (
        AuthUserRead(email=identity.email, name=identity.name, picture_url=identity.picture_url)
        if identity.email
        else None
    )
    return AuthStatusRead(auth_enabled=True, configured=configured, authenticated=True, user=user, missing=missing)


@router.get("/login", name="auth_login")
def auth_login(request: Request, next: str = Query(default="/"), session: Session = Depends(get_session)) -> Response:
    if not auth_enabled():
        raise HTTPException(status_code=404, detail="Authentication is disabled")
    missing = missing_auth_config()
    if missing:
        raise HTTPException(status_code=503, detail="Authentication is not configured; set " + ", ".join(missing))

    state, row = create_oauth_state(session, _safe_next(next))
    url = authorize_url(
        client_id=settings.google_client_id.strip(),
        redirect_uri=_callback_url(request),
        state=state,
        code_challenge=pkce_challenge(row.code_verifier),
    )
    response = RedirectResponse(url=url, status_code=302)
    set_oauth_state_cookie(response, request, state)
    return response


@router.get("/callback", name="auth_callback")
async def auth_callback(
    request: Request,
    session: Session = Depends(get_session),
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> Response:
    if not auth_enabled():
        raise HTTPException(status_code=404, detail="Authentication is disabled")

    response: RedirectResponse | None = None
    stored_cookie = request.cookies.get(OAUTH_STATE_COOKIE)
    state_ok = bool(
        state and stored_cookie and hmac.compare_digest(state.encode("utf-8"), stored_cookie.encode("utf-8"))
    )
    pending = consume_oauth_state(session, state) if state_ok else None
    if pending is None:
        if error:
            response = _login_error_redirect("denied")
        else:
            log.warning("oauth callback state rejected")
            response = _login_error_redirect("state")
        clear_oauth_state_cookie(response, request)
        return response

    if error or not code:
        response = _login_error_redirect("denied")
        clear_oauth_state_cookie(response, request)
        return response

    try:
        access_token = await exchange_code(
            code=code,
            code_verifier=pending.code_verifier,
            redirect_uri=_callback_url(request),
        )
        profile = await fetch_userinfo(access_token)
    except OAuthError as exc:
        log.warning("google oauth failed", error=str(exc))
        response = _login_error_redirect("oauth")
        clear_oauth_state_cookie(response, request)
        return response

    email = profile_email(profile)
    if email is None:
        log.warning("google profile has no verified email")
        response = _login_error_redirect("email_unverified")
        clear_oauth_state_cookie(response, request)
        return response
    if email not in allowed_emails():
        log.warning("google sign-in rejected for unlisted account", email=email)
        response = _login_error_redirect("not_allowed")
        clear_oauth_state_cookie(response, request)
        return response

    token, _row = create_session(
        session,
        email=email,
        name=str(profile.get("name") or ""),
        picture_url=str(profile.get("picture") or ""),
    )
    response = RedirectResponse(url=pending.next_path, status_code=302)
    clear_oauth_state_cookie(response, request)
    set_session_cookie(response, request, token)
    log.info("signed in", email=email)
    return response


@router.post("/logout", status_code=204)
def auth_logout(request: Request, session: Session = Depends(get_session)) -> Response:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        revoke_session(session, token)
    response = Response(status_code=204)
    clear_session_cookie(response, request)
    return response
