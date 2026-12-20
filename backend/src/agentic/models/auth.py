"""Sign-in sessions and pending OAuth state."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Field, SQLModel

from .base import new_id, utcnow


class AuthSession(SQLModel, table=True):
    """One signed-in browser session. Only the hash of its cookie token is stored."""

    id: str = Field(default_factory=new_id, primary_key=True)
    token_hash: str = Field(index=True, unique=True)
    email: str = Field(index=True)
    name: str = ""
    picture_url: str = ""
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime


class AuthOAuthState(SQLModel, table=True):
    """A short-lived OAuth login attempt: CSRF state, PKCE verifier, and return path."""

    id: str = Field(primary_key=True)
    code_verifier: str = ""
    next_path: str = "/"
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime = Field(index=True)
