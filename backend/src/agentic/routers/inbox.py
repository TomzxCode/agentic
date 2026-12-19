"""Inbox: suggestions of things to do, derived from the current state.

The rules live in ``inbox.py`` (pure, database-free); this router loads the rows
they need, hands them over, and wraps the result in a report. Nothing is stored,
so a suggestion disappears as soon as the action it offers changes the state it
was derived from.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, col, select

from ..db import get_session
from ..inbox import KIND_RANK, build_poke_suggestions, build_review_suggestions, build_suggestions
from ..models.base import utcnow
from ..models.changes import Change
from ..models.items import Association, SourceItem
from ..models.repositories import Worktree
from ..models.tasks import Task
from ..my_pulls import fetch_my_pulls, known_github_repositories
from ..review_scan import configured_review_nudge_slo, configured_review_slo, stored_review_requests
from ..schemas.inbox import InboxReport
from ..settings_store import resolve_github_login
from ..task_statuses import closed_status_values, get_task_statuses

router = APIRouter(prefix="/api/inbox", tags=["inbox"])


@router.get("", response_model=InboxReport)
def get_inbox(session: Session = Depends(get_session)) -> InboxReport:
    """The current list of suggested actions, ordered by kind."""
    tasks = list(session.exec(select(Task).order_by(col(Task.updated_at).desc())).all())
    items_by_id = {item.id: item for item in session.exec(select(SourceItem)).all()}

    task_item_ids: dict[str, list[str]] = {}
    for assoc in session.exec(select(Association)).all():
        task_item_ids.setdefault(assoc.task_id, []).append(assoc.item_id)

    task_worktrees: dict[str, list[Worktree]] = {}
    for worktree in session.exec(select(Worktree)).all():
        task_worktrees.setdefault(worktree.task_id, []).append(worktree)

    task_changes: dict[str, list[Change]] = {}
    for change in session.exec(select(Change)).all():
        task_changes.setdefault(change.task_id, []).append(change)

    closed = closed_status_values(get_task_statuses(session))
    suggestions = build_suggestions(
        tasks,
        items_by_id,
        task_item_ids,
        task_worktrees,
        task_changes,
        viewer_login=resolve_github_login(session),
        closed_statuses=closed,
        change_ignored_statuses=closed - {"done"},
    )
    suggestions += build_review_suggestions(
        stored_review_requests(session),
        configured_review_slo(session),
        utcnow(),
    )
    nudge_slo = configured_review_nudge_slo(session)
    if nudge_slo is not None:
        # The user's own open pull requests, from the same read the My PRs page
        # uses (shared, briefly cached). A read that failed carries no pull
        # requests, so the inbox renders without the nudge rather than with
        # stale guesses.
        report = fetch_my_pulls(
            resolve_github_login(session),
            known_github_repositories(session),
        )
        suggestions += build_poke_suggestions(report["pulls"], nudge_slo, utcnow())
    suggestions.sort(key=lambda suggestion: KIND_RANK.get(suggestion["kind"], 99))
    return InboxReport(generated_at=utcnow(), count=len(suggestions), suggestions=suggestions)


__all__ = ["router"]
