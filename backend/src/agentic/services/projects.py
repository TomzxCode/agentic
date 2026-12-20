"""Project helpers shared by task creators and startup migration."""

from __future__ import annotations

from sqlmodel import Session, col, select

from ..models.projects import Project
from ..models.tasks import Task
from ..task_statuses import default_status_value, get_project_statuses, get_task_statuses, status_values

DEFAULT_PROJECT_NAME = "Default"


def default_project(session: Session) -> Project:
    """The project auto-created tasks belong to: the first project, else Default."""
    project = session.exec(select(Project).order_by(col(Project.created_at), col(Project.id))).first()
    if project is not None:
        return project
    project = Project(
        name=DEFAULT_PROJECT_NAME,
        task_statuses=[dict(status) for status in get_task_statuses(session)],
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def ensure_tasks_have_project(session: Session) -> int:
    """Attach every pre-existing unassigned task to a Default project.

    Creates the Default project using the app's current status set when an old
    row has no project. Returns the number of tasks moved.
    """
    tasks = list(session.exec(select(Task).where(col(Task.project_id).is_(None))).all())
    if not tasks:
        return 0
    project = session.exec(select(Project).where(col(Project.name) == DEFAULT_PROJECT_NAME)).first()
    if project is None:
        project = Project(
            name=DEFAULT_PROJECT_NAME,
            task_statuses=[dict(status) for status in get_task_statuses(session)],
        )
        session.add(project)
        session.commit()
        session.refresh(project)
    statuses = get_project_statuses(session, project)
    valid = set(status_values(statuses))
    fallback = default_status_value(statuses)
    for task in tasks:
        task.project_id = project.id
        if task.status not in valid:
            task.status = fallback
        session.add(task)
    session.commit()
    return len(tasks)
