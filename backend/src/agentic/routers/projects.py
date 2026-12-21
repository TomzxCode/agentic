"""Projects: named groups that tasks belong to."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete as sa_delete
from sqlalchemy import func
from sqlmodel import Session, col, select

from ..crud import get_or_404
from ..db import get_session
from ..models.agents import Harness
from ..models.base import utcnow
from ..models.projects import Project
from ..models.repositories import ProjectRepository, Repository
from ..models.tasks import Task
from ..schemas.projects import ProjectCreate, ProjectRead, ProjectUpdate
from ..task_statuses import (
    ensure_project_statuses_removable,
    get_project_statuses,
    get_task_statuses,
    normalize_statuses,
    parse_task_statuses,
)

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _normalize_harness_id(session: Session, value: str | None) -> str | None:
    if value is None:
        return None
    harness_id = value.strip() or None
    if harness_id is not None and session.get(Harness, harness_id) is None:
        raise HTTPException(status_code=404, detail="Harness not found")
    return harness_id


def _normalize_model(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def _task_counts(session: Session) -> dict[str, int]:
    rows = session.exec(
        select(Task.project_id, func.count(col(Task.id)))
        .where(col(Task.project_id).is_not(None))
        .group_by(col(Task.project_id))
    ).all()
    return {project_id: count for project_id, count in rows if project_id}


def _project_repository_ids(session: Session, project_id: str) -> list[str]:
    return [
        member.repository_id
        for member in session.exec(
            select(ProjectRepository)
            .where(ProjectRepository.project_id == project_id)
            .order_by(col(ProjectRepository.created_at))
        ).all()
    ]


def _repository_ids_by_project(session: Session) -> dict[str, list[str]]:
    ids: dict[str, list[str]] = {}
    for member in session.exec(select(ProjectRepository).order_by(col(ProjectRepository.created_at))).all():
        ids.setdefault(member.project_id, []).append(member.repository_id)
    return ids


def _set_project_repositories(session: Session, project_id: str, repository_ids: list[str]) -> None:
    session.exec(sa_delete(ProjectRepository).where(col(ProjectRepository.project_id) == project_id))
    seen: set[str] = set()
    for repository_id in repository_ids:
        if repository_id in seen or session.get(Repository, repository_id) is None:
            continue
        seen.add(repository_id)
        session.add(ProjectRepository(project_id=project_id, repository_id=repository_id))
    session.commit()


def _project_read(
    session: Session,
    project: Project,
    task_count: int = 0,
    repository_ids: list[str] | None = None,
) -> ProjectRead:
    return ProjectRead(
        id=project.id,
        name=project.name,
        description=project.description,
        harness_id=project.harness_id,
        model=project.model,
        task_statuses=get_project_statuses(session, project),
        repository_ids=(repository_ids if repository_ids is not None else _project_repository_ids(session, project.id)),
        task_count=task_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _statuses_or_422(
    session: Session,
    rows: list[dict[str, object]] | str,
    project_id: str | None = None,
) -> list[dict[str, object]]:
    try:
        statuses = parse_task_statuses(rows) if isinstance(rows, str) else normalize_statuses(list(rows))
        if project_id is not None:
            ensure_project_statuses_removable(session, project_id, statuses)
        return statuses
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"task_statuses: {exc}") from exc


@router.get("", response_model=list[ProjectRead])
def list_projects(session: Session = Depends(get_session)) -> list[ProjectRead]:
    counts = _task_counts(session)
    repository_ids = _repository_ids_by_project(session)
    projects = session.exec(select(Project).order_by(func.lower(col(Project.name)))).all()
    return [
        _project_read(session, project, counts.get(project.id, 0), repository_ids.get(project.id, []))
        for project in projects
    ]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, session: Session = Depends(get_session)) -> ProjectRead:
    project = get_or_404(session, Project, project_id, "Project not found")
    return _project_read(session, project, _task_counts(session).get(project.id, 0))


@router.post("", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, session: Session = Depends(get_session)) -> ProjectRead:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    if payload.task_statuses is None:
        statuses = [dict(status) for status in get_task_statuses(session)]
    else:
        statuses = _statuses_or_422(session, payload.task_statuses)
    project = Project(
        name=name,
        description=payload.description,
        harness_id=_normalize_harness_id(session, payload.harness_id),
        model=_normalize_model(payload.model),
        task_statuses=statuses,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    _set_project_repositories(session, project.id, payload.repository_ids)
    return _project_read(session, project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(project_id: str, payload: ProjectUpdate, session: Session = Depends(get_session)) -> ProjectRead:
    project = get_or_404(session, Project, project_id, "Project not found")
    data = payload.model_dump(exclude_unset=True)
    repository_ids = data.pop("repository_ids", None)
    if "name" in data and data["name"] is not None:
        name = data["name"].strip()
        if not name:
            raise HTTPException(status_code=400, detail="Name is required")
        project.name = name
    if "description" in data and data["description"] is not None:
        project.description = data["description"]
    if "harness_id" in data:
        project.harness_id = _normalize_harness_id(session, data["harness_id"])
    if "model" in data:
        project.model = _normalize_model(data["model"])
    if "task_statuses" in data:
        rows = data["task_statuses"]
        if rows is None:
            rows = [dict(status) for status in get_task_statuses(session)]
        project.task_statuses = _statuses_or_422(session, rows, project_id=project.id)
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)
    if repository_ids is not None:
        _set_project_repositories(session, project.id, repository_ids)
    return _project_read(session, project, _task_counts(session).get(project.id, 0))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str, session: Session = Depends(get_session)) -> None:
    get_or_404(session, Project, project_id, "Project not found")
    tasks = session.exec(select(Task).where(col(Task.project_id) == project_id)).all()
    if tasks:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot delete a project with {len(tasks)} task{'s' if len(tasks) != 1 else ''}; "
                "move or delete them first"
            ),
        )
    session.exec(sa_delete(ProjectRepository).where(col(ProjectRepository.project_id) == project_id))
    session.exec(sa_delete(Project).where(col(Project.id) == project_id))
    session.commit()
