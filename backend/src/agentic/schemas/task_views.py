"""Request/response models for saved task list views."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .base import ORMModel

TaskGrouping = Literal["", "status", "priority", "person", "tag", "repository", "project"]
TaskSort = Literal["updated", "created", "priority", "status", "deadline", "title"]
SortDirection = Literal["asc", "desc"]


class TaskViewFilters(BaseModel):
    search: str = ""
    tags: list[str] = []
    people: list[str] = []
    statuses: list[str] = []
    priorities: list[str] = []
    repositories: list[str] = []
    projects: list[str] = []
    harnesses: list[str] = []
    models: list[str] = []
    requesters: list[str] = []
    deadlines: list[str] = []
    states: list[str] = []


class TaskViewColumn(BaseModel):
    id: str
    visible: bool = True


class TaskViewConfig(BaseModel):
    filters: TaskViewFilters = Field(default_factory=TaskViewFilters)
    group_by: TaskGrouping = ""
    sub_group_by: TaskGrouping = ""
    sort_by: TaskSort = "updated"
    sort_dir: SortDirection = "desc"
    columns: list[TaskViewColumn] = []
    deadline_window: int = Field(default=7, ge=1, le=365)


class TaskViewCreate(BaseModel):
    name: str = ""
    config: TaskViewConfig = Field(default_factory=TaskViewConfig)


class TaskViewUpdate(BaseModel):
    name: str | None = None
    config: TaskViewConfig | None = None


class TaskViewRead(ORMModel):
    id: str
    name: str
    config: TaskViewConfig
    created_at: datetime
    updated_at: datetime
