"""Pydantic request/response models for projects."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from .base import ORMModel


class ProjectCreate(BaseModel):
    name: str = ""
    description: str = ""
    harness_id: str | None = None
    model: str | None = None
    repository_ids: list[str] = []
    # Omit to start from the app's current task status set.
    task_statuses: list[dict[str, object]] | str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    harness_id: str | None = None
    model: str | None = None
    repository_ids: list[str] | None = None
    task_statuses: list[dict[str, object]] | str | None = None


class ProjectRead(ORMModel):
    id: str
    name: str
    description: str
    harness_id: str | None = None
    model: str | None = None
    task_statuses: list[dict[str, object]] = []
    repository_ids: list[str] = []
    task_count: int = 0
    created_at: datetime
    updated_at: datetime
