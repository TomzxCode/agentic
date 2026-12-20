"""SQLModel table for projects, the grouping a task belongs to."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from .base import new_id, utcnow


class Project(SQLModel, table=True):
    """A named grouping of tasks, with optional default executor and model.

    A task in the project with a null executor or model inherits the project's
    default for that field.
    """

    id: str = Field(default_factory=new_id, primary_key=True)
    name: str
    description: str = ""
    # The executor new tasks in this project inherit; None falls back to the
    # default harness.
    harness_id: str | None = Field(default=None, foreign_key="harness.id")
    # The model new tasks in this project inherit; None falls back to the
    # effective executor's default model.
    model: str | None = None
    # The project's task status vocabulary. None uses the app-wide setting.
    task_statuses: list[dict[str, Any]] | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
