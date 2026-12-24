"""Saved task list views: named filters, grouping, sorting, and columns."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlmodel import Session, col, select

from ..crud import get_or_404
from ..db import get_session
from ..models.base import utcnow
from ..models.task_views import TaskView
from ..schemas.task_views import TaskViewConfig, TaskViewCreate, TaskViewRead, TaskViewUpdate

router = APIRouter(prefix="/api/task-views", tags=["task-views"])


def _clean_list(values: list[str]) -> list[str]:
    """Trim, drop empty entries, and de-duplicate while preserving order."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _normalize_config(config: TaskViewConfig) -> TaskViewConfig:
    filters = config.filters
    columns: list[dict[str, Any]] = []
    seen: set[str] = set()
    for column in config.columns:
        column_id = column.id.strip()
        if not column_id or column_id in seen:
            continue
        seen.add(column_id)
        columns.append({"id": column_id, "visible": column.visible})
    group_by = config.group_by
    sub_group_by = config.sub_group_by if config.sub_group_by != group_by else ""
    return TaskViewConfig(
        filters=filters.model_copy(
            update={
                "search": filters.search.strip(),
                "tags": _clean_list(filters.tags),
                "people": _clean_list(filters.people),
                "statuses": _clean_list(filters.statuses),
                "priorities": _clean_list(filters.priorities),
                "repositories": _clean_list(filters.repositories),
                "projects": _clean_list(filters.projects),
                "harnesses": _clean_list(filters.harnesses),
                "models": _clean_list(filters.models),
                "requesters": _clean_list(filters.requesters),
                "deadlines": _clean_list(filters.deadlines),
                "states": _clean_list(filters.states),
            }
        ),
        group_by=group_by,
        sub_group_by=sub_group_by,
        sort_by=config.sort_by,
        sort_dir=config.sort_dir,
        columns=columns,
        deadline_window=config.deadline_window,
    )


def _view_read(view: TaskView) -> TaskViewRead:
    return TaskViewRead(
        id=view.id,
        name=view.name,
        config=TaskViewConfig.model_validate(view.config or {}),
        created_at=view.created_at,
        updated_at=view.updated_at,
    )


def _check_name(session: Session, name: str, *, excluding_id: str | None = None) -> str:
    clean = name.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Name is required")
    for existing in session.exec(select(TaskView)).all():
        if existing.id == excluding_id:
            continue
        if existing.name.casefold() == clean.casefold():
            raise HTTPException(status_code=409, detail="A task view with that name already exists")
    return clean


@router.get("", response_model=list[TaskViewRead])
def list_task_views(session: Session = Depends(get_session)) -> list[TaskViewRead]:
    """List every saved task view, alphabetically by name."""
    views = session.exec(select(TaskView).order_by(func.lower(col(TaskView.name)))).all()
    return [_view_read(view) for view in views]


@router.get("/{view_id}", response_model=TaskViewRead)
def get_task_view(view_id: str, session: Session = Depends(get_session)) -> TaskViewRead:
    view = get_or_404(session, TaskView, view_id, "Task view not found")
    return _view_read(view)


@router.post("", response_model=TaskViewRead, status_code=201)
def create_task_view(payload: TaskViewCreate, session: Session = Depends(get_session)) -> TaskViewRead:
    name = _check_name(session, payload.name)
    config = _normalize_config(payload.config)
    view = TaskView(name=name, config=config.model_dump())
    session.add(view)
    session.commit()
    session.refresh(view)
    return _view_read(view)


@router.patch("/{view_id}", response_model=TaskViewRead)
def update_task_view(view_id: str, payload: TaskViewUpdate, session: Session = Depends(get_session)) -> TaskViewRead:
    view = get_or_404(session, TaskView, view_id, "Task view not found")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        view.name = _check_name(session, data["name"], excluding_id=view.id)
    if "config" in data and data["config"] is not None:
        config = TaskViewConfig.model_validate(data["config"])
        view.config = _normalize_config(config).model_dump()
    view.updated_at = utcnow()
    session.add(view)
    session.commit()
    session.refresh(view)
    return _view_read(view)


@router.delete("/{view_id}", status_code=204)
def delete_task_view(view_id: str, session: Session = Depends(get_session)) -> None:
    view = get_or_404(session, TaskView, view_id, "Task view not found")
    session.delete(view)
    session.commit()
