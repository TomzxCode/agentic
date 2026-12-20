from __future__ import annotations

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete as sa_delete
from sqlmodel import Session, select

from agentic import auth as auth_module
from agentic.config import settings
from agentic.db import create_db_and_tables, engine
from agentic.main import app
from agentic.models.auth import AuthOAuthState, AuthSession
from agentic.models.base import utcnow
from agentic.routers import auth as auth_router


@pytest.fixture
def auth_cleanup():
    create_db_and_tables()
    yield
    with Session(engine) as session:
        session.exec(sa_delete(AuthOAuthState))
        session.exec(sa_delete(AuthSession))
        session.commit()


@pytest.fixture
def auth_on(monkeypatch, auth_cleanup):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "google_client_id", "client-id")
    monkeypatch.setattr(settings, "google_client_secret", "client-secret")
    monkeypatch.setattr(settings, "auth_allowed_emails", "Owner@Example.com")
    monkeypatch.setattr(settings, "auth_api_token", "api-token")
    monkeypatch.setattr(settings, "auth_redirect_url", "http://testserver/api/auth/callback")
    yield


def _mock_google(monkeypatch, profile: dict | None = None, *, error: Exception | None = None):
    async def fake_exchange(*, code: str, code_verifier: str, redirect_uri: str) -> str:
        assert code
        assert code_verifier
        assert redirect_uri == "http://testserver/api/auth/callback"
        if error is not None:
            raise error
        return "google-access-token"

    async def fake_userinfo(access_token: str) -> dict:
        assert access_token == "google-access-token"
        return profile or {
            "email": "owner@example.com",
            "email_verified": True,
            "name": "Owner",
            "picture": "https://example.com/owner.png",
        }

    monkeypatch.setattr(auth_router, "exchange_code", fake_exchange)
    monkeypatch.setattr(auth_router, "fetch_userinfo", fake_userinfo)


def _login(client: TestClient, next_path: str = "/tasks"):
    response = client.get("/api/auth/login", params={"next": next_path}, follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    query = parse_qs(urlsplit(location).query)
    return query, response


def test_auth_is_off_by_default():
    with TestClient(app) as client:
        status = client.get("/api/auth/status").json()
        assert status["auth_enabled"] is False
        assert status["authenticated"] is True
        assert client.get("/api/tasks").status_code == 200
        assert client.get("/api/auth/login", follow_redirects=False).status_code == 404
        assert client.post("/api/auth/logout").status_code == 204


def test_protected_routes_require_a_session(monkeypatch, auth_on):
    with TestClient(app) as client:
        status = client.get("/api/auth/status").json()
        assert status["auth_enabled"] is True
        assert status["configured"] is True
        assert status["authenticated"] is False
        assert status["missing"] == []

        assert client.get("/api/tasks").status_code == 401
        assert client.post("/api/tasks", json={"title": "x"}).status_code == 401
        assert client.get("/docs").status_code == 401
        assert client.get("/openapi.json").status_code == 401
        assert client.get("/api/health").status_code == 200
        # Inbound webhook hooks carry their own secret rather than a login session.
        assert client.post("/api/hooks/missing", json={}).status_code == 404


def test_google_oauth_login_sets_session_and_logout_clears_it(monkeypatch, auth_on):
    _mock_google(monkeypatch)
    with TestClient(app) as client:
        query, _response = _login(client)
        location = _response.headers["location"]
        assert location.startswith(auth_module.GOOGLE_AUTHORIZE_URL + "?")
        assert query["client_id"] == ["client-id"]
        assert query["redirect_uri"] == ["http://testserver/api/auth/callback"]
        assert query["response_type"] == ["code"]
        assert query["scope"] == ["openid email profile"]
        assert query["code_challenge_method"] == ["S256"]
        assert query["state"][0]
        assert query["code_challenge"][0] != query["state"][0]

        state = query["state"][0]
        assert client.cookies.get(auth_module.OAUTH_STATE_COOKIE) == state

        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": state},
            follow_redirects=False,
        )
        assert callback.status_code == 302
        assert callback.headers["location"] == "/tasks"
        assert client.cookies.get(auth_module.SESSION_COOKIE)

        status = client.get("/api/auth/status").json()
        assert status["authenticated"] is True
        assert status["user"]["email"] == "owner@example.com"
        assert status["user"]["name"] == "Owner"
        assert client.get("/api/tasks").status_code == 200

        logout = client.post("/api/auth/logout")
        assert logout.status_code == 204
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None
        assert client.get("/api/tasks").status_code == 401
        assert client.get("/api/auth/status").json()["authenticated"] is False


def test_oauth_callback_rejects_state_mismatch(monkeypatch, auth_on):
    _mock_google(monkeypatch)
    with TestClient(app) as client:
        _login(client)
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": "different-state"},
            follow_redirects=False,
        )
        assert callback.status_code == 302
        assert callback.headers["location"] == "/?auth_error=state"
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None
        assert client.get("/api/tasks").status_code == 401


def test_oauth_callback_rejects_state_without_cookie(monkeypatch, auth_on):
    _mock_google(monkeypatch)
    with TestClient(app) as client:
        query, _response = _login(client)
        client.cookies.clear()
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/?auth_error=state"
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None


def test_oauth_callback_rejects_unlisted_account(monkeypatch, auth_on):
    _mock_google(monkeypatch, {"email": "someone@example.com", "email_verified": True})
    with TestClient(app) as client:
        query, _response = _login(client)
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/?auth_error=not_allowed"
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None


def test_oauth_callback_rejects_unverified_email(monkeypatch, auth_on):
    _mock_google(monkeypatch, {"email": "owner@example.com", "email_verified": False})
    with TestClient(app) as client:
        query, _response = _login(client)
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/?auth_error=email_unverified"
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None


def test_oauth_callback_handles_google_error(monkeypatch, auth_on):
    _mock_google(monkeypatch, error=auth_module.OAuthError("boom"))
    with TestClient(app) as client:
        query, _response = _login(client)
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/?auth_error=oauth"
        assert client.cookies.get(auth_module.SESSION_COOKIE) is None


def test_oauth_callback_handles_denied_consent(monkeypatch, auth_on):
    with TestClient(app) as client:
        query, _response = _login(client)
        callback = client.get(
            "/api/auth/callback",
            params={"error": "access_denied", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/?auth_error=denied"


def test_login_rejects_external_next_paths(monkeypatch, auth_on):
    _mock_google(monkeypatch)
    with TestClient(app) as client:
        query, _response = _login(client, next_path="https://evil.example/steal")
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/"

        client.cookies.clear()
        query, _response = _login(client, next_path="//evil.example")
        callback = client.get(
            "/api/auth/callback",
            params={"code": "auth-code", "state": query["state"][0]},
            follow_redirects=False,
        )
        assert callback.headers["location"] == "/"


def test_static_bearer_token_authenticates_api_and_docs(monkeypatch, auth_on):
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer api-token"}
        assert client.get("/api/tasks", headers=headers).status_code == 200
        assert client.get("/api/tasks", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert client.get("/api/tasks").status_code == 401
        assert client.get("/docs", headers=headers).status_code == 200
        status = client.get("/api/auth/status", headers=headers).json()
        assert status["authenticated"] is True
        assert status["user"] is None


def test_rpc_token_authenticates_rpc(monkeypatch, auth_on):
    monkeypatch.setattr(settings, "rpc_token", "rpc-secret")
    with TestClient(app) as client:
        body = {"jsonrpc": "2.0", "id": 1, "method": "not-a-method"}
        denied = client.post("/rpc", json=body)
        assert denied.status_code == 401
        allowed = client.post("/rpc", json=body, headers={"Authorization": "Bearer rpc-secret"})
        assert allowed.status_code != 401


def test_expired_session_is_rejected_and_removed(monkeypatch, auth_on):
    with Session(engine) as session:
        token, row = auth_module.create_session(session, email="owner@example.com")
        row.expires_at = utcnow() - timedelta(seconds=1)
        session.add(row)
        session.commit()
        row_id = row.id

    with TestClient(app) as client:
        client.cookies.set(auth_module.SESSION_COOKIE, token)
        assert client.get("/api/tasks").status_code == 401

    with Session(engine) as session:
        assert session.get(AuthSession, row_id) is None


def test_auth_enabled_without_configuration_fails_closed(monkeypatch, auth_cleanup):
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    monkeypatch.setattr(settings, "auth_allowed_emails", "")
    monkeypatch.setattr(settings, "auth_api_token", "")

    with TestClient(app) as client:
        status = client.get("/api/auth/status").json()
        assert status["auth_enabled"] is True
        assert status["configured"] is False
        assert status["authenticated"] is False
        assert set(status["missing"]) == {
            "AGENTIC_GOOGLE_CLIENT_ID",
            "AGENTIC_GOOGLE_CLIENT_SECRET",
            "AGENTIC_AUTH_ALLOWED_EMAILS",
        }
        assert client.get("/api/auth/login").status_code == 503
        assert client.get("/api/tasks").status_code == 503


def test_auth_session_token_is_stored_hashed(auth_cleanup):
    with Session(engine) as session:
        token, _row = auth_module.create_session(session, email="a@example.com", name="A")
        rows = session.exec(select(AuthSession)).all()
        assert rows
        assert all(row.token_hash != token for row in rows)
        assert auth_module.resolve_session(session, token) is not None
