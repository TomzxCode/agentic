"""The task statuses a user configures, and the defaults they start from.

Statuses are a user-facing vocabulary: a value stored on the task, a label and
emoji for display, and whether the status is closed (finished work). The value
never changes once a task uses it, so renaming a label is always safe.

``done`` and ``archived`` are required because the stack, the process view, and
the cycle-time metrics depend on them; every other default can be removed when
no task uses it, and new statuses can be added.
"""

from __future__ import annotations

import json
import re

import structlog
from sqlmodel import Session, col, func, select

from .models.system import Setting
from .models.tasks import Task

log = structlog.get_logger(__name__)

SETTING_KEY = "task_statuses"
REQUIRED_STATUSES = ("done", "archived")
STATUS_VALUE_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
MAX_VALUE_LENGTH = 32
MAX_LABEL_LENGTH = 40
MAX_EMOJI_LENGTH = 16

# The statuses a fresh install starts with, in workflow order. The emoji is what
# the status picker and task rows show, so the list reads at a glance. Keep this
# in step with frontend/src/statuses.js, which paints before settings load.
DEFAULT_TASK_STATUSES: list[dict[str, object]] = [
    {"value": "open", "label": "Open", "emoji": "⚪", "closed": False},
    {"value": "in_progress", "label": "In progress", "emoji": "🔵", "closed": False},
    {"value": "in_review", "label": "In review", "emoji": "👀", "closed": False},
    {"value": "rework", "label": "Rework", "emoji": "🔁", "closed": False},
    {"value": "blocked_on_human", "label": "Blocked on human", "emoji": "🙋", "closed": False},
    {"value": "blocked_on_dependencies", "label": "Blocked on dependencies", "emoji": "⛓️", "closed": False},
    {"value": "merging", "label": "Merging", "emoji": "🔀", "closed": False},
    {"value": "done", "label": "Done", "emoji": "✅", "closed": True},
    {"value": "cancelled", "label": "Cancelled", "emoji": "🚫", "closed": True},
    {"value": "archived", "label": "Archived", "emoji": "📦", "closed": True},
]


def default_statuses() -> list[dict[str, object]]:
    """A fresh copy of the default statuses, safe for callers to mutate."""
    return [dict(status) for status in DEFAULT_TASK_STATUSES]


def parse_task_statuses(raw: str | None) -> list[dict[str, object]]:
    """Validate and normalize the JSON status list. Raises ``ValueError``."""
    if raw is None or not str(raw).strip():
        return default_statuses()
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ValueError("must be a JSON list of statuses") from exc
    if not isinstance(data, list):
        raise ValueError("must be a JSON list of statuses")
    return normalize_statuses(data)


def normalize_statuses(data: list[object]) -> list[dict[str, object]]:
    """Validate and normalize a status list (already decoded). Raises ``ValueError``."""
    statuses: list[dict[str, object]] = []
    seen: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict):
            raise ValueError("each status must be an object")
        value = str(entry.get("value") or "").strip()
        if not STATUS_VALUE_RE.match(value) or len(value) > MAX_VALUE_LENGTH:
            raise ValueError(f"invalid status value {value!r}; use lowercase letters, digits, and underscores")
        if value in seen:
            raise ValueError(f"duplicate status value {value!r}")
        seen.add(value)
        label = str(entry.get("label") or "").strip()
        if not label:
            raise ValueError(f"status {value!r} needs a label")
        if len(label) > MAX_LABEL_LENGTH:
            raise ValueError(f"status {value!r} label is too long")
        emoji = str(entry.get("emoji") or "").strip()
        if len(emoji) > MAX_EMOJI_LENGTH:
            raise ValueError(f"status {value!r} emoji is too long")
        closed = bool(entry.get("closed", False)) or value in REQUIRED_STATUSES
        statuses.append({"value": value, "label": label, "emoji": emoji, "closed": closed})

    missing = [value for value in REQUIRED_STATUSES if value not in seen]
    if missing:
        raise ValueError(f"{', '.join(missing)} must stay in the list")
    if not any(not status["closed"] for status in statuses):
        raise ValueError("keep at least one in-flight status")
    return statuses


def get_task_statuses(session: Session) -> list[dict[str, object]]:
    """The configured app-wide statuses, falling back to the defaults when unset."""
    row = session.get(Setting, SETTING_KEY)
    try:
        return parse_task_statuses(row.value if row is not None else None)
    except ValueError:
        # A hand-edited setting should not take the whole app down; the defaults
        # keep task reads and writes working until it is corrected.
        log.warning("invalid task_statuses setting; using defaults")
        return default_statuses()


def get_project_statuses(session: Session, project: object | None) -> list[dict[str, object]]:
    """The status list configured for a project, else the app-wide setting."""
    if project is None:
        return get_task_statuses(session)
    raw = getattr(project, "task_statuses", None)
    if raw:
        try:
            return normalize_statuses(list(raw))
        except ValueError:
            log.warning("invalid project task_statuses; using app defaults")
    return get_task_statuses(session)


def get_statuses_for_project_id(session: Session, project_id: str | None) -> list[dict[str, object]]:
    """The statuses a task in *project_id* follows (app-wide when unassigned)."""
    if project_id:
        from .models.projects import Project

        project = session.get(Project, project_id)
        if project is not None:
            return get_project_statuses(session, project)
    return get_task_statuses(session)


def get_statuses_for_task(session: Session, task: object) -> list[dict[str, object]]:
    return get_statuses_for_project_id(session, getattr(task, "project_id", None))


def status_values(statuses: list[dict[str, object]]) -> list[str]:
    return [str(status["value"]) for status in statuses]


def closed_status_values(statuses: list[dict[str, object]]) -> set[str]:
    return {str(status["value"]) for status in statuses if status["closed"]}


def in_flight_status_values(statuses: list[dict[str, object]]) -> list[str]:
    return [str(status["value"]) for status in statuses if not status["closed"]]


def default_status_value(statuses: list[dict[str, object]]) -> str:
    """The status a new task starts in: the first in-flight one."""
    in_flight = in_flight_status_values(statuses)
    return in_flight[0] if in_flight else status_values(statuses)[0]


def validate_status_value(value: str, statuses: list[dict[str, object]]) -> None:
    """Raise ``ValueError`` when *value* is not one of the configured statuses."""
    if value not in status_values(statuses):
        raise ValueError(f"Unknown status {value!r}")


def status_uses(session: Session, values: set[str], *, project_id: str | None = None) -> dict[str, int]:
    """How many tasks currently hold each of *values*."""
    if not values:
        return {}
    query = select(Task.status, func.count()).where(col(Task.status).in_(values))
    if project_id is not None:
        query = query.where(col(Task.project_id) == project_id)
    rows = session.exec(query.group_by(col(Task.status))).all()
    return {str(status): int(count) for status, count in rows}


def ensure_statuses_removable(session: Session, statuses: list[dict[str, object]]) -> None:
    """Refuse a list that drops a status some app-level task still uses."""
    configured = set(status_values(statuses))
    stored = {
        str(status)
        for status in session.exec(select(Task.status).where(col(Task.project_id).is_(None)).distinct()).all()
    }
    used = status_uses(session, stored - configured)
    if used:
        detail = ", ".join(
            f"{value!r} on {count} task{'s' if count != 1 else ''}" for value, count in sorted(used.items())
        )
        raise ValueError(f"Cannot remove a status still in use: {detail}")


def ensure_project_statuses_removable(session: Session, project_id: str, statuses: list[dict[str, object]]) -> None:
    """Refuse a project status list that drops a status its tasks still use."""
    configured = set(status_values(statuses))
    stored = {
        str(status)
        for status in session.exec(select(Task.status).where(col(Task.project_id) == project_id).distinct()).all()
    }
    used = status_uses(session, stored - configured, project_id=project_id)
    if used:
        detail = ", ".join(
            f"{value!r} on {count} task{'s' if count != 1 else ''}" for value, count in sorted(used.items())
        )
        raise ValueError(f"Cannot remove a status still in use: {detail}")
