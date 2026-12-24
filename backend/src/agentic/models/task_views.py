"""SQLModel table for saved task list views."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from .base import new_id, utcnow


class TaskView(SQLModel, table=True):
    """A named task list configuration: filters, grouping, sorting, columns.

    The configuration is stored as JSON so the web app owns the list of
    display fields. Views are user content rather than per-device preferences,
    so they live on the server and are available from every client.
    """

    id: str = Field(default_factory=new_id, primary_key=True)
    name: str
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
