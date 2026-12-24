"""CLI commands for saved task list views."""

from __future__ import annotations

import json
import sys

from cyclopts import App

from .. import runtime
from ..render import _join
from ..runtime import emit, safe

view_app = App(name="view", help="Create and manage saved task list views.")


def register(app: App) -> None:
    app.command(view_app)


def _parse_config(raw: str | None) -> tuple[dict | None, bool]:
    if raw is None:
        return None, True
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None, False
    if not isinstance(parsed, dict):
        return None, False
    return parsed, True


def _view_line(view: dict) -> str:
    return f"{view.get('id', '')}  {view.get('name', '')}"


@view_app.command(name="list")
@safe
def view_list() -> str:
    """List saved task views."""
    with runtime._client() as client:
        views = client.list_task_views()
    return emit(views, _join(views, _view_line))


@view_app.command(name="get")
@safe
def view_get(view_id: str) -> str:
    """Show one saved task view."""
    with runtime._client() as client:
        view = client.get_task_view(view_id)
    return emit(view, _view_line(view))


@view_app.command(name="create")
@safe
def view_create(name: str, config: str | None = None) -> str | int:
    """Create a saved task view, with an optional JSON config."""
    parsed, ok = _parse_config(config)
    if not ok:
        print("error: --config must be a JSON object", file=sys.stderr)
        return 1
    with runtime._client() as client:
        view = client.create_task_view(name, config=parsed)
    return emit(view, f"created {view['id']}  {view.get('name', name)}")


@view_app.command(name="update")
@safe
def view_update(view_id: str, name: str | None = None, config: str | None = None) -> str | int:
    """Rename a saved task view or replace its configuration."""
    parsed, ok = _parse_config(config)
    if not ok:
        print("error: --config must be a JSON object", file=sys.stderr)
        return 1
    with runtime._client() as client:
        view = client.update_task_view(view_id, name=name, config=parsed)
    return emit(view, f"updated {view['id']}  {view.get('name', '')}")


@view_app.command(name="delete")
@safe
def view_delete(view_id: str) -> str:
    """Delete a saved task view."""
    with runtime._client() as client:
        client.delete_task_view(view_id)
    return emit({"deleted": view_id}, f"deleted {view_id}")
