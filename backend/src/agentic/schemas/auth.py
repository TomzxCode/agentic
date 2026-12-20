"""Authentication request and response schemas."""

from __future__ import annotations

from sqlmodel import SQLModel


class AuthUserRead(SQLModel):
    email: str
    name: str = ""
    picture_url: str = ""


class AuthStatusRead(SQLModel):
    auth_enabled: bool
    configured: bool
    authenticated: bool
    user: AuthUserRead | None = None
    missing: list[str] = []
