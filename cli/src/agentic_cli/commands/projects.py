"""CLI commands."""

from __future__ import annotations

import json
import sys

from cyclopts import App

from .. import runtime
from ..render import _join, _project_line
from ..runtime import emit, safe

project_app = App(name="project", help="Create and manage projects.")


def register(app: App) -> None:
    app.command(project_app)


def _parse_status_list(raw: str | None) -> tuple[list[dict[str, object]] | None, bool]:
    if raw is None:
        return None, True
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None, False
    if not isinstance(parsed, list):
        return None, False
    return parsed, True


@project_app.command(name="list")
@safe
def project_list() -> str:
    """List projects with their task counts."""
    with runtime._client() as client:
        projects = client.list_projects()
    return emit(projects, _join(projects, _project_line))


@project_app.command(name="get")
@safe
def project_get(project_id: str) -> str:
    """Show one project."""
    with runtime._client() as client:
        project = client.get_project(project_id)
    return emit(project, _project_line(project))


@project_app.command(name="create")
@safe
def project_create(
    name: str,
    description: str = "",
    harness_id: str | None = None,
    model: str | None = None,
    repository_ids: list[str] | None = None,
    task_statuses: str | None = None,
) -> str | int:
    """Create a project, with optional default executor, model, repositories, and JSON task statuses."""
    statuses, ok = _parse_status_list(task_statuses)
    if not ok:
        print("error: --task-statuses must be a JSON list of statuses", file=sys.stderr)
        return 1
    with runtime._client() as client:
        project = client.create_project(
            name=name,
            description=description,
            harness_id=harness_id,
            model=model,
            repository_ids=repository_ids,
            task_statuses=statuses,
        )
    return emit(project, f"created {project['id']}  {project['name']}")


@project_app.command(name="update")
@safe
def project_update(
    project_id: str,
    name: str | None = None,
    description: str | None = None,
    harness_id: str | None = None,
    model: str | None = None,
    repository_ids: list[str] | None = None,
    task_statuses: str | None = None,
    clear_harness_id: bool = False,
    clear_model: bool = False,
    clear_repository_ids: bool = False,
) -> str | int:
    """Update a project's fields, including its default executor, model, repositories, and task statuses."""
    fields: dict[str, object] = {}
    if name is not None:
        fields["name"] = name
    if description is not None:
        fields["description"] = description
    if harness_id is not None:
        fields["harness_id"] = harness_id
    if clear_harness_id:
        fields["harness_id"] = None
    if model is not None:
        fields["model"] = model
    if clear_model:
        fields["model"] = None
    if repository_ids is not None:
        fields["repository_ids"] = repository_ids
    if clear_repository_ids:
        fields["repository_ids"] = []
    if task_statuses is not None:
        statuses, ok = _parse_status_list(task_statuses)
        if not ok:
            print("error: --task-statuses must be a JSON list of statuses", file=sys.stderr)
            return 1
        fields["task_statuses"] = statuses
    with runtime._client() as client:
        project = client.update_project(project_id, **fields)
    return emit(project, f"updated {project['id']}  {_project_line(project)}")


@project_app.command(name="delete")
@safe
def project_delete(project_id: str) -> str:
    """Delete a project; its tasks stay and become unassigned."""
    with runtime._client() as client:
        client.delete_project(project_id)
    return emit({"deleted": project_id}, f"deleted {project_id}")
