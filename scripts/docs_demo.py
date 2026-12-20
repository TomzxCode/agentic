#!/usr/bin/env python3
"""Build the demo data the documentation screenshots are captured from.

The screenshots in ``docs/assets`` come from a disposable instance, not the
real ``~/.agentic`` database. This script recreates that instance: a coherent
set of tasks, people, repositories, items, changes, schedules, execution graphs,
webhooks, review reports, PR-feedback files, and colleague-decision notes. It
also writes the ``ghx``, ``gh``, and ``slackx`` stubs the demo server answers
GitHub and Slack reads from.

Usage (from the repository root)::

    uv run --no-sync python scripts/docs_demo.py
    uv run --no-sync python scripts/docs_demo.py --serve
    uv run --no-sync python scripts/docs_demo.py --dir /tmp/mydemo --port 8700

The default data directory is ``/tmp/opencode/agentic-docs-demo``. The script
resets it, seeds the database and file stores, starts a temporary server to seed
the graph and webhook rows, and stops it. ``--serve`` then leaves the demo
server running in the foreground so ``scripts/docs_screenshots.mjs`` can capture
the documentation images.

The demo data is fictional. Nothing here touches your real database.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = Path("/tmp/opencode/agentic-docs-demo")
DEFAULT_PORT = 8700

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help=f"demo data directory (default: {DEFAULT_DIR})")
parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"demo server port (default: {DEFAULT_PORT})")
parser.add_argument("--serve", action="store_true", help="leave the demo server running in the foreground when done")
args = parser.parse_args()

DEMO = args.dir.expanduser().resolve()
REPOS = DEMO / "repos"
SDLC = DEMO / "sdlc"
NOTES = DEMO / "notes"
WORKTREES = DEMO / "worktrees"
BIN = DEMO / "bin"
PORT = args.port

if DEMO.exists():
    shutil.rmtree(DEMO)
for path in (DEMO, REPOS, SDLC, NOTES, WORKTREES, BIN):
    path.mkdir(parents=True, exist_ok=True)

# The backend reads its configuration at import time, so the demo environment
# is set before any agentic module is imported.
os.environ.update(
    {
        "AGENTIC_DATA_DIR": str(DEMO),
        "AGENTIC_SDLC_DIR": str(SDLC),
        "AGENTIC_NOTES_DIR": str(NOTES),
        "AGENTIC_WORKTREE_ROOT": str(WORKTREES),
        "AGENTIC_GITHUB_LOGIN": "ada",
        "AGENTIC_WARM_HARNESS_SESSION": "0",
        "AGENTIC_ITEM_REFRESH_TICK": "0",
        "AGENTIC_REVIEW_AUTO_POKE_TICK": "0",
        "AGENTIC_SCHEDULED_TASK_TICK": "0",
        "AGENTIC_GHX_CACHE_REFRESH_INTERVAL": "",
        "AGENTIC_REVIEW_SLO": "1d",
        "AGENTIC_REVIEW_NUDGE_SLO": "1d",
    }
)

import httpx  # noqa: E402
from sqlmodel import Session  # noqa: E402

from agentic.db import create_db_and_tables, engine  # noqa: E402
from agentic.models.agents import AgentSession  # noqa: E402
from agentic.models.changes import Change  # noqa: E402
from agentic.models.checklists import ChecklistItem  # noqa: E402
from agentic.models.items import (  # noqa: E402
    Association,
    ItemPerson,
    Person,
    PersonAlias,
    PersonNote,
    SourceItem,
    TaskPerson,
    TaskRequester,
)
from agentic.models.repositories import (  # noqa: E402
    Repository,
    RepositoryGroup,
    RepositoryGroupMember,
    TaskRepository,
    Worktree,
)
from agentic.models.schedules import ScheduledTask, ScheduledTaskRun  # noqa: E402
from agentic.models.system import MetricBaseline, PageVisit, Setting  # noqa: E402
from agentic.models.tasks import StackEntry, Task, TaskDependency, TaskSession, TimelineEvent  # noqa: E402

NOW = datetime.now(UTC)


def ago(**kwargs: float) -> datetime:
    return NOW - timedelta(**kwargs)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run(*command: str, cwd: Path | None = None) -> None:
    subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True)


# --- git repositories -------------------------------------------------------
def git_repo(name: str, remote: str) -> Repository:
    path = REPOS / name
    path.mkdir(parents=True, exist_ok=True)
    run("git", "init", "-q", "-b", "main", str(path))
    run("git", "config", "user.email", "ada@example.com", cwd=path)
    run("git", "config", "user.name", "Ada Lovelace", cwd=path)
    (path / "README.md").write_text(f"# {name}\n\nDemo checkout for the Agentic docs.\n", encoding="utf-8")
    run("git", "add", ".", cwd=path)
    run("git", "commit", "-qm", "Initial commit", cwd=path)
    run("git", "remote", "add", "origin", remote, cwd=path)
    return Repository(name=name, path=str(path), remote_url=remote, default_branch="main")


create_db_and_tables()

main_task_id = ""

with Session(engine) as session:
    repositories = {
        "checkout-api": git_repo("checkout-api", "git@github.com:TomzxCode/checkout-api.git"),
        "agentic": git_repo("agentic", "https://github.com/TomzxCode/agentic.git"),
        "notifications": git_repo("notifications", "git@github.com:TomzxCode/notifications.git"),
    }
    for repository in repositories.values():
        session.add(repository)
    session.commit()
    for repository in repositories.values():
        session.refresh(repository)

    group = RepositoryGroup(
        name="webhook reliability",
        description="checkout-api and notifications, the services behind the billing retry work.",
        created_at=ago(days=45),
    )
    session.add(group)
    session.commit()
    session.refresh(group)
    for name in ("checkout-api", "notifications"):
        session.add(
            RepositoryGroupMember(group_id=group.id, repository_id=repositories[name].id, created_at=ago(days=45))
        )
    session.commit()

    # --- people -------------------------------------------------------------
    def person(name: str, aliases: list[str], note: str | None = None) -> Person:
        row = Person(name=name, notes="", created_at=ago(days=90), updated_at=ago(days=90))
        session.add(row)
        session.commit()
        session.refresh(row)
        for alias in aliases:
            session.add(PersonAlias(person_id=row.id, value=alias, created_at=ago(days=90)))
        if note:
            session.add(PersonNote(person_id=row.id, content=note, created_at=ago(days=30)))
        session.commit()
        return row

    ada = person("Ada Lovelace", ["ada"], "Owns the billing platform and the paid plans.")
    riley = person("Riley Chen", ["riley"], "On call this week; knows the checkout edge cases.")
    grace = person("Grace Hopper", ["grace"], "Reviews most of the backend changes.")
    alan = person("Alan Turing", ["alan"])
    katherine = person("Katherine Johnson", ["katherine"], "Product partner for billing.")

    # --- tasks --------------------------------------------------------------
    def add_task(
        *,
        title: str,
        status: str,
        priority: int = 1,
        tags: list[str] | None = None,
        description: str = "",
        summary: str = "",
        created: datetime | None = None,
        transitions: list[tuple[datetime, str, str]] | None = None,
        checklist: list[tuple[str, bool]] | None = None,
    ) -> Task:
        created_at = created or ago(days=10)
        task = Task(
            title=title,
            description=description,
            status=status,
            priority=priority,
            tags=tags or [],
            group_id=group.id if title.startswith("Ship the billing") else None,
            summary=summary,
            context_updated_at=ago(hours=6) if summary else None,
            created_at=created_at,
            updated_at=NOW,
        )
        session.add(task)
        session.commit()
        session.refresh(task)
        session.add(
            TimelineEvent(
                task_id=task.id,
                type="created",
                message="Created the task",
                client="web",
                actor="human",
                created_at=created_at,
            )
        )
        last = created_at
        for when, before, after in transitions or []:
            session.add(
                TimelineEvent(
                    task_id=task.id,
                    type="updated",
                    message=f"Moved to {after.replace('_', ' ')}",
                    data_json={"changes": {"status": {"from": before, "to": after}}},
                    client="web",
                    actor="human",
                    created_at=when,
                )
            )
            last = when
        session.add(
            TimelineEvent(
                task_id=task.id,
                type="updated",
                message="Edited the description",
                data_json={"changes": {"description": {"from": "", "to": description[:60]}}},
                client="web",
                actor="human",
                created_at=last + timedelta(hours=3),
            )
        )
        for index, (text, done) in enumerate(checklist or []):
            session.add(
                ChecklistItem(
                    task_id=task.id,
                    text=text,
                    position=index,
                    done=done,
                    done_at=ago(days=2) if done else None,
                    created_at=created_at,
                    updated_at=ago(days=2) if done else created_at,
                )
            )
        session.commit()
        session.refresh(task)
        return task

    main = add_task(
        title="Ship the billing webhook retry queue",
        status="in_progress",
        priority=1,
        tags=["billing", "backend", "infra"],
        description=(
            "Failed webhook deliveries are dropped today, so a customer can miss an invoice event and never know.\n\n"
            "Add a retry queue with exponential backoff for five attempts, then a dead-letter list in the "
            "admin console."
        ),
        summary="The queue is written and tested. The dead-letter view in the admin console is the last piece.",
        created=ago(days=40),
        transitions=[
            (ago(days=28), "open", "in_progress"),
            (ago(days=9), "in_progress", "rework"),
            (ago(days=7), "rework", "in_progress"),
        ],
        checklist=[
            ("Write the retry queue and its backoff policy", True),
            ("Add the dead-letter list to the admin console", False),
            ("Document the retry window for support", False),
        ],
    )
    deps = add_task(
        title="Upgrade the frontend dependencies",
        status="open",
        priority=1,
        tags=["deps", "frontend"],
        description="Bump the Vue, Vite, and Vitest set together, then the AG Grid pair.",
        created=ago(days=12),
    )
    search = add_task(
        title="Migrate the search index to v2",
        status="blocked_on_dependencies",
        priority=2,
        tags=["search", "backend"],
        description="The reindex needs the new queue before it can run without dropping writes.",
        created=ago(days=30),
        transitions=[
            (ago(days=20), "open", "in_progress"),
            (ago(days=5), "in_progress", "blocked_on_dependencies"),
        ],
    )
    handoff = add_task(
        title="Draft the on-call handoff template",
        status="open",
        priority=0,
        tags=["docs", "process"],
        description="A short page the outgoing on-call fills in: open incidents, parked work, and who to ask.",
        created=ago(days=6),
    )
    latency = add_task(
        title="Instrument the checkout API latency",
        status="in_progress",
        priority=1,
        tags=["analytics", "backend"],
        description="Record a per-route timing summary and surface the slowest routes in diagnostics.",
        summary="Timings are recorded per request. The diagnostics summary is written and waiting for review.",
        created=ago(days=25),
        transitions=[(ago(days=10), "open", "in_progress")],
        checklist=[
            ("Record the per-route timings", True),
            ("Add the diagnostics summary", True),
            ("Publish a dashboard", False),
        ],
    )
    vendored = add_task(
        title="Review the vendored pricing library",
        status="blocked_on_human",
        priority=2,
        tags=["billing", "security"],
        description=(
            "The vendor shipped a patch that rewrites the tax table. Security needs to sign off before we vendor it."
        ),
        created=ago(days=22),
        transitions=[
            (ago(days=18), "open", "in_progress"),
            (ago(days=8), "in_progress", "blocked_on_human"),
        ],
    )
    sso = add_task(
        title="Add SSO to the admin console",
        status="open",
        priority=1,
        tags=["auth", "frontend"],
        description="SAML login for the admin console, with a fallback for the local operator account.",
        created=ago(days=18),
    )
    report = add_task(
        title="Write the Q4 reliability report",
        status="in_progress",
        priority=1,
        tags=["docs", "reliability"],
        description="Pull the incident list and the SLO history into one page for the quarter review.",
        created=ago(days=15),
        transitions=[(ago(days=6), "open", "in_progress")],
    )
    ingest = add_task(
        title="Fix the flaky ingest test",
        status="in_progress",
        priority=2,
        tags=["ci", "test"],
        description="The fixture depends on a wall clock hour; freeze it at a fixed instant.",
        summary="Reproduced twice in the same worker. The fixture now builds its dates from a frozen clock.",
        created=ago(days=9),
        transitions=[(ago(days=2), "open", "in_progress")],
        checklist=[
            ("Reproduce the failure in one worker", True),
            ("Freeze the fixture clock", True),
            ("Run the suite ten times", False),
        ],
    )
    metrics_job = add_task(
        title="Split the metrics job into a worker",
        status="open",
        priority=0,
        tags=["metrics", "backend"],
        description="The daily rollup blocks the API for four seconds. Move it to the queue.",
        created=ago(days=5),
    )
    beta = add_task(
        title="Prepare the beta migration checklist",
        status="open",
        priority=1,
        tags=["docs", "process"],
        description="Every table, every backfill, and the order to run them in for the beta cutover.",
        created=ago(days=4),
    )
    time_page = add_task(
        title="Time page: where the hours went",
        status="done",
        priority=1,
        tags=["docs", "metrics"],
        description="A timeline of foreground time per page, read from the app's own traffic.",
        created=ago(days=70),
        transitions=[
            (ago(days=66), "open", "in_progress"),
            (ago(days=60), "in_progress", "done"),
        ],
        checklist=[("Record page visits", True), ("Draw the timeline", True), ("Add the daily trend", True)],
    )
    stale_reports = add_task(
        title="Review queue: flag stale reports",
        status="done",
        priority=1,
        tags=["reviews"],
        description="A report that lags the newest reviewed commit must show as stale.",
        created=ago(days=65),
        transitions=[
            (ago(days=62), "open", "in_progress"),
            (ago(days=50), "in_progress", "done"),
        ],
    )
    plan_issue = add_task(
        title="Plan for issue #8",
        status="archived",
        priority=0,
        tags=["planning"],
        description="An early sketch that the roadmap replaced.",
        created=ago(days=80),
        transitions=[
            (ago(days=78), "open", "in_progress"),
            (ago(days=75), "in_progress", "done"),
            (ago(days=70), "done", "archived"),
        ],
    )
    latency_github = add_task(
        title="Record per-call GitHub API latency",
        status="done",
        priority=1,
        tags=["analytics", "github"],
        description="Time every ghx call and keep the p50 and p95 in the diagnostics read.",
        created=ago(days=55),
        transitions=[
            (ago(days=52), "open", "in_progress"),
            (ago(days=45), "in_progress", "done"),
        ],
    )
    sqlite_backend = add_task(
        title="SQLite backend for issue/PR storage",
        status="done",
        priority=2,
        tags=["storage"],
        description="Store GitHub issues and pull requests locally so listing them does not hit the API.",
        created=ago(days=60),
        transitions=[
            (ago(days=57), "open", "in_progress"),
            (ago(days=50), "in_progress", "done"),
        ],
    )

    # Dependencies: the handoff waits on the retry queue, the report on the worker.
    session.add(TaskDependency(before_id=main.id, after_id=handoff.id, created_at=ago(days=6)))
    session.add(TaskDependency(before_id=metrics_job.id, after_id=report.id, created_at=ago(days=5)))
    session.add(TaskDependency(before_id=ingest.id, after_id=deps.id, created_at=ago(days=9)))
    session.commit()

    for name in ("checkout-api", "agentic"):
        session.add(TaskRepository(task_id=main.id, repository_id=repositories[name].id, created_at=ago(days=40)))
    for name in ("agentic",):
        session.add(TaskRepository(task_id=deps.id, repository_id=repositories[name].id, created_at=ago(days=12)))
        session.add(TaskRepository(task_id=search.id, repository_id=repositories[name].id, created_at=ago(days=30)))
        session.add(TaskRepository(task_id=ingest.id, repository_id=repositories[name].id, created_at=ago(days=9)))
    session.add(
        TaskRepository(task_id=latency.id, repository_id=repositories["checkout-api"].id, created_at=ago(days=25))
    )
    session.add(
        TaskRepository(task_id=vendored.id, repository_id=repositories["checkout-api"].id, created_at=ago(days=22))
    )
    session.commit()

    for task, who in ((main, riley), (main, grace), (latency, grace), (ingest, grace), (report, katherine)):
        session.add(TaskPerson(task_id=task.id, person_id=who.id, created_at=ago(days=20)))
    session.add(TaskRequester(task_id=main.id, person_id=ada.id, created_at=ago(days=40)))
    session.add(TaskRequester(task_id=report.id, person_id=katherine.id, created_at=ago(days=15)))
    session.commit()

    # Worktree and recorded session for the main task.
    wt_path = WORKTREES / main.id / "retry-queue"
    wt_path.parent.mkdir(parents=True, exist_ok=True)
    run(
        "git",
        "-C",
        str(REPOS / "checkout-api"),
        "worktree",
        "add",
        "-b",
        "retry-queue",
        str(wt_path),
        "HEAD",
    )
    session.add(
        Worktree(
            task_id=main.id,
            repository_id=repositories["checkout-api"].id,
            branch="retry-queue",
            path=str(wt_path),
            created_at=ago(hours=9),
        )
    )
    session.add(
        AgentSession(
            task_id=main.id,
            session_id="ses_8f3c2a1b",
            label="retry queue repro",
            cwd=str(wt_path),
            created_at=ago(hours=8),
        )
    )
    session.commit()

    # Focus stack.
    for position, task in enumerate([main, ingest, latency, report, deps]):
        entry = StackEntry(
            task_id=task.id,
            position=position,
            is_current=position == 0,
            created_at=ago(hours=10 - position),
        )
        session.add(entry)
        session.commit()
        session.refresh(entry)
        if position == 0:
            session.add(TaskSession(stack_entry_id=entry.id, started_at=ago(hours=2)))
    session.commit()

    # --- items --------------------------------------------------------------
    def item(
        *,
        source: str,
        kind: str,
        title: str,
        url: str | None = None,
        content: str = "",
        external_id: str | None = None,
        metadata: dict | None = None,
        created: datetime | None = None,
    ) -> SourceItem:
        row = SourceItem(
            source=source,
            kind=kind,
            title=title,
            url=url,
            content=content,
            external_id=external_id,
            metadata_json=metadata or {},
            fetched_at=ago(hours=2),
            created_at=created or ago(days=20),
            updated_at=ago(hours=2),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return row

    note_one = item(
        source="note",
        kind="note",
        title="Revert the read alias to the 6.x index.",
        content=(
            "1. Revert the read alias to the 6.x index.\n\n"
            "2. Drain the dual-write queue.\n\n"
            "3. Page the on-call if error rates stay above 1%."
        ),
        created=ago(days=3),
    )
    note_two = item(
        source="note",
        kind="note",
        title="Sandbox tenant already has RETRY_QUEUE_ENABLED on.",
        content=(
            "Sandbox tenant already has RETRY_QUEUE_ENABLED on. Production stays off until the dead-letter view ships."
        ),
        created=ago(days=2),
    )
    issue = item(
        source="github",
        kind="issue",
        title="Repository view: keep the selected repository across visits",
        url="https://github.com/TomzxCode/agentic/issues/12",
        external_id="TomzxCode/agentic#12",
        metadata={"number": 12, "state": "open", "author": "grace", "labels": ["frontend"]},
        created=ago(days=8),
    )
    pull = item(
        source="github",
        kind="pull_request",
        title="Keep the repository filters between visits",
        url="https://github.com/TomzxCode/agentic/pull/19",
        external_id="TomzxCode/agentic#19",
        metadata={"number": 19, "state": "open", "author": "ada", "is_draft": False},
        created=ago(days=7),
    )
    slack = item(
        source="slack",
        kind="thread",
        title="Billing retries paging the on-call",
        url="https://acme.slack.com/archives/C0123ABCDEF/p1700000000000100",
        external_id="C0123ABCDEF:1700000000000100",
        content=(
            "riley: The retry queue paged us twice last night. The backoff works, but the dead-letter alert "
            "fires too early.\n\n"
            "ada: Let's raise the alert threshold to ten failed deliveries and write down the retry window.\n\n"
            "riley: I'll add it to the handoff template."
        ),
        metadata={"channel": "C0123ABCDEF", "channel_name": "help-ml-infrastructure"},
        created=ago(days=4),
    )
    design = item(
        source="url",
        kind="url",
        title="Designing retry queues with exponential backoff",
        url="https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/",
        metadata={"site": "AWS Builders' Library"},
        created=ago(days=12),
    )
    gdrive = item(
        source="gdrive",
        kind="document",
        title="Billing retry design doc",
        url="https://docs.google.com/document/d/1BillingRetryDemoDoc/edit",
        metadata={"mime": "application/vnd.google-apps.document"},
        created=ago(days=18),
    )
    readme = item(
        source="file",
        kind="file",
        title="checkout-api/README.md",
        url=str(REPOS / "checkout-api" / "README.md"),
        content="# checkout-api\n\nDemo checkout for the Agentic docs.\n",
        created=ago(days=40),
    )
    merged_pull = item(
        source="github",
        kind="pull_request",
        title="Cache the webhook signatures",
        url="https://github.com/TomzxCode/checkout-api/pull/142",
        external_id="TomzxCode/checkout-api#142",
        metadata={"number": 142, "state": "merged", "author": "ada"},
        created=ago(days=5),
    )
    closed_issue = item(
        source="github",
        kind="issue",
        title="Document the retry window for support",
        url="https://github.com/TomzxCode/agentic/issues/31",
        external_id="TomzxCode/agentic#31",
        metadata={"number": 31, "state": "closed", "author": "grace"},
        created=ago(days=9),
    )

    for note_item in (note_one, note_two):
        session.add(Association(task_id=main.id, item_id=note_item.id, created_at=note_item.created_at))
    for linked, when in (
        (issue, ago(days=8)),
        (pull, ago(days=7)),
        (design, ago(days=12)),
        (gdrive, ago(days=18)),
        (readme, ago(days=40)),
    ):
        session.add(Association(task_id=main.id, item_id=linked.id, created_at=when))
    session.add(Association(task_id=handoff.id, item_id=slack.id, created_at=ago(days=4)))
    session.add(Association(task_id=handoff.id, item_id=note_two.id, created_at=ago(days=2)))
    session.add(Association(task_id=handoff.id, item_id=closed_issue.id, created_at=ago(days=9)))
    session.add(Association(task_id=latency_github.id, item_id=merged_pull.id, created_at=ago(days=5)))
    session.commit()

    session.add(ItemPerson(item_id=pull.id, person_id=grace.id, created_at=ago(days=7)))
    session.add(ItemPerson(item_id=issue.id, person_id=grace.id, created_at=ago(days=8)))
    session.add(ItemPerson(item_id=slack.id, person_id=riley.id, created_at=ago(days=4)))
    session.commit()

    # --- changes ------------------------------------------------------------
    def change(
        task: Task,
        title: str,
        change_class: str,
        accepted_days: float | None,
        *,
        intervened: bool = False,
        status: str = "accepted",
        repository: str = "agentic",
    ) -> Change:
        accepted_at = ago(days=accepted_days) if accepted_days is not None else None
        opened_at = (accepted_at - timedelta(days=1)) if accepted_at else ago(days=10)
        row = Change(
            task_id=task.id,
            title=title,
            change_class=change_class,
            status=status,
            repository_id=repositories[repository].id,
            human_intervened=intervened,
            intervention_count=2 if intervened else 0,
            opened_at=opened_at,
            verified_at=(accepted_at + timedelta(hours=2)) if accepted_at else None,
            accepted_at=accepted_at,
            created_at=opened_at,
            updated_at=accepted_at or opened_at,
        )
        session.add(row)
        session.commit()
        return row

    change(main, "Add the retry queue and tests", "feature", 7, repository="checkout-api")
    change(main, "Fix webhook signing for rotated secrets", "bugfix", 6, intervened=True, repository="checkout-api")
    change(latency, "Record per-call latency", "feature", 20, repository="checkout-api")
    change(report, "Draft the reliability review checklist", "docs", 12)
    change(time_page, "Build the Time page", "feature", 28)
    change(latency_github, "Cache GitHub API timings", "feature", 22)
    change(metrics_job, "Move the metrics rollup to the worker", "refactor", 3)
    change(ingest, "Stabilize the ingest fixture clock", "test", 4)
    change(latency_github, "Drop the duplicate latency counter", "refactor", 9, status="reverted")
    change(sso, "Sketch the SAML login", "feature", None, status="proposed")
    change(beta, "Write the beta migration checklist", "docs", None, status="proposed")

    session.add(MetricBaseline(metric="autonomy_rate", value=0.35, captured_at=ago(days=40)))
    session.add(MetricBaseline(metric="yield", value=0.82, captured_at=ago(days=40)))
    session.commit()

    # --- scheduled tasks ----------------------------------------------------
    def schedule(name: str, command: str, cron: str, *, hours_ago: int, next_hours: int) -> ScheduledTask:
        row = ScheduledTask(
            name=name,
            command=command,
            cwd=str(repositories["agentic"].path),
            schedule=cron,
            timezone="Europe/Paris",
            enabled=True,
            last_run_at=ago(hours=hours_ago),
            next_run_at=NOW + timedelta(hours=next_hours),
            created_at=ago(days=30),
            updated_at=ago(hours=hours_ago),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return row

    backup = schedule("Nightly database backup", "make backup", "0 3 * * *", hours_ago=9, next_hours=15)
    deps_sync = schedule(
        "Refresh dependency notes", "scripts/dev.py --help >/dev/null", "0 9 * * 1", hours_ago=52, next_hours=116
    )
    cleanup = schedule("Prune merged worktrees", "git worktree prune", "30 18 * * 5", hours_ago=120, next_hours=48)
    session.add(
        ScheduledTaskRun(
            scheduled_task_id=backup.id,
            status="succeeded",
            exit_code=0,
            output="database copied to /var/backups/agentic-2026-12-01.db\n",
            started_at=ago(hours=9, minutes=1),
            ended_at=ago(hours=9),
        )
    )
    session.add(
        ScheduledTaskRun(
            scheduled_task_id=deps_sync.id,
            status="succeeded",
            exit_code=0,
            output="notes refreshed\n",
            started_at=ago(days=2, minutes=1),
            ended_at=ago(days=2),
        )
    )
    session.add(
        ScheduledTaskRun(
            scheduled_task_id=cleanup.id,
            status="failed",
            exit_code=1,
            output="fatal: not a git repository\n",
            started_at=ago(days=5, minutes=1),
            ended_at=ago(days=5),
        )
    )
    session.commit()

    # --- settings -----------------------------------------------------------
    for key, value in {
        "github_login": "ada",
        "on_call_channel": "#help-ml-infrastructure",
        "on_call_config": json.dumps(
            {
                "frequency_minutes": 5,
                "rotation_starts_at": ago(days=1).strftime("%Y-%m-%dT%H:%M"),
                "rotation_ends_at": (NOW + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M"),
            }
        ),
        "review_slo": "1d",
        "review_nudge_slo": "1d",
        "ghx_cache_refresh_interval": "",
    }.items():
        session.add(Setting(key=key, value=value, updated_at=ago(days=1)))
    session.commit()

    # --- page visits for the Time page -------------------------------------
    routes = [
        ("/", "tasks", "Tasks"),
        ("/inbox", "inbox", "Inbox"),
        ("/reviews", "reviews", "Review queue"),
        ("/my-pulls", "my-pulls", "My PRs"),
        ("/stack", "stack", "Stack"),
        ("/graph", "graph", "Graph"),
        ("/metrics", "metrics", "Metrics"),
        ("/process", "process", "Process"),
        ("/items", "items", "Items"),
        ("/settings", "settings", "Settings"),
    ]
    for day in range(7):
        for index, (path, route, title) in enumerate(routes):
            if (day + index) % 3 == 0:
                continue
            start = ago(days=day, hours=9 - index)
            duration = (6 + (index * 7) % 25) * 60_000
            session.add(
                PageVisit(
                    path=path,
                    route_name=route,
                    title=title,
                    started_at=start,
                    ended_at=start + timedelta(milliseconds=duration),
                    duration_ms=duration,
                )
            )
    session.commit()
    main_task_id = main.id

    # A leftover worktree on a finished task, so the inbox offers to prune it.
    report_wt = WORKTREES / time_page.id / "q4-report"
    report_wt.parent.mkdir(parents=True, exist_ok=True)
    run(
        "git",
        "-C",
        str(REPOS / "agentic"),
        "worktree",
        "add",
        "-b",
        "q4-report",
        str(report_wt),
        "HEAD",
    )
    session.add(
        Worktree(
            task_id=time_page.id,
            repository_id=repositories["agentic"].id,
            branch="q4-report",
            path=str(report_wt),
            created_at=ago(days=20),
        )
    )
    session.commit()

# --- review, feedback, and decisions file stores ----------------------------
STEPS = [
    "assess-pr-risk",
    "summarize-behavior-changes",
    "adversarial-pr-review",
    "analyze-test-coverage",
    "validate-pr",
    "verify-pr",
    "review-pr",
]
STEP_VERDICTS = {
    "assess-pr-risk": ("fast-track", 0.86),
    "summarize-behavior-changes": ("informational", 0.9),
    "adversarial-pr-review": ("holds", 0.8),
    "analyze-test-coverage": ("pass", 0.84),
    "validate-pr": ("right-thing", 0.88),
    "verify-pr": ("pass", 0.9),
    "review-pr": ("pass", 0.92),
}


def iso(days: float = 0, hours: float = 0) -> str:
    return (NOW - timedelta(days=days, hours=hours)).isoformat()


def review_dir(owner: str, repo: str, number: int) -> Path:
    return SDLC / owner / repo / "pull-requests" / str(number)


def write_reports(
    owner: str,
    repo: str,
    number: int,
    *,
    title: str,
    state: str = "OPEN",
    author: str = "ada",
    review: str = "approved",
    created: str = "2026-11-28 09:12",
    labels: str = "billing, backend",
    commit: str = "a1b2c3d",
    reviewed_days: float = 1.5,
    overrides: dict[str, tuple[str, float]] | None = None,
    stale: dict[str, str] | None = None,
) -> None:
    directory = review_dir(owner, repo, number)
    reviewed_at = iso(days=reviewed_days)
    overrides = overrides or {}
    stale = stale or {}
    for step in STEPS:
        verdict, score = overrides.get(step, STEP_VERDICTS[step])
        sha = stale.get(step, commit)
        extra: dict[str, object] = {}
        if step == "assess-pr-risk":
            extra = {"risk": "low" if verdict == "fast-track" else "medium", "confidence": "high"}
        if step == "adversarial-pr-review":
            extra = {"reproduced_count": 0, "unproven_count": 1 if verdict == "unproven" else 0}
        marker = {"step": step, "sha": sha, "verdict": verdict, "score": score, "reviewed_at": reviewed_at, **extra}
        body = [f"<!-- {json.dumps(marker)} -->", "", f"# {step.replace('-', ' ').title()}", ""]
        if step == "assess-pr-risk":
            body += [f"Risk: {str(extra['risk']).title()}", "", f"Confidence: {str(extra['confidence']).title()}", ""]
        body += ["The change is small and the tests cover the paths it touches.", ""]
        write(directory / f"{step}.{sha}.md", "\n".join(body))

    write(
        directory / "gh-pr-view.md",
        "\n".join(
            [
                f"#{number} {title}",
                f"{state} • opened by {author} • 3 comment(s)",
                "",
                "Branch: feature-branch → main",
                f"Labels: {labels}",
                f"Created: {created}",
                f"URL: https://github.com/{owner}/{repo}/pull/{number}",
                f"Review: {review}",
                "",
                "── Comment 1 by riley (2026-11-30 10:04)",
                "The retry delay needs a cap, otherwise a long outage backs off for hours.",
                "",
                "── Comment 2 by grace (2026-11-30 15:22)",
                "Agreed, and please log the attempt count.",
                "",
            ]
        ),
    )


write_reports(
    "TomzxCode",
    "agentic",
    21,
    title="Charge the retry queue with exponential backoff",
    review="changes requested",
    reviewed_days=1.2,
    overrides={
        "assess-pr-risk": ("decide", 0.62),
        "adversarial-pr-review": ("unproven", 0.58),
        "verify-pr": ("partial", 0.7),
        "review-pr": ("changes-requested", 0.55),
    },
    stale={"verify-pr": "9f8e7d6", "review-pr": "9f8e7d6"},
)
write_reports(
    "TomzxCode",
    "agentic",
    19,
    title="Keep the repository filters between visits",
    commit="b2c3d4e",
    reviewed_days=3.4,
)
write_reports(
    "TomzxCode",
    "checkout-api",
    147,
    title="Expose per-call latency in the diagnostics output",
    review="review required",
    labels="observability, api",
    commit="c3d4e5f",
    reviewed_days=2.1,
    overrides={
        "assess-pr-risk": ("investigate", 0.66),
        "validate-pr": ("partially-right", 0.7),
        "verify-pr": ("fail", 0.3),
        "review-pr": ("changes-requested", 0.35),
    },
)
write_reports(
    "TomzxCode",
    "checkout-api",
    145,
    title="Fall back to the CLI when the RPC server is down",
    labels="tools, resilience",
    commit="d4e5f6a",
    reviewed_days=5.5,
)

feedback_dir = review_dir("TomzxCode", "agentic", 21) / "feedback"
write(
    feedback_dir / "comment-1.md",
    """---
feedback_id: comment-1
kind: review-comment
repo: TomzxCode/agentic
pr: "21"
author: riley
created_at: 2026-11-30T10:04:00Z
head_commit: a1b2c3d
analyzed_at: 2026-11-30T11:00:00Z
recommendation: implement
confidence: high
session_link: ""
decision: null
decided_at: null
executed_at: null
---
# Cap the retry delay

## Comment
The retry delay needs a cap, otherwise a long outage backs off for hours.

## Analysis
The current schedule doubles the delay for five attempts. The last delay is
about 26 minutes, which is already longer than the alert window.

## Recommended action
Cap the delay at five minutes and keep the five attempts.

## Suggested reply
Good catch. Capping it at five minutes, so the last attempt still lands inside the alert window.

## Suggested change
```python
delay = min(base * (2**attempt), 300)
```
""",
)
write(
    feedback_dir / "comment-2.md",
    """---
feedback_id: comment-2
kind: review-comment
repo: TomzxCode/agentic
pr: "21"
author: grace
created_at: 2026-11-30T15:22:00Z
head_commit: a1b2c3d
analyzed_at: 2026-11-30T16:00:00Z
recommendation: implement
confidence: medium
session_link: ""
decision: defer
decided_at: 2026-11-30T18:00:00Z
executed_at: null
---
# Log the attempt count

## Comment
Agreed, and please log the attempt count.

## Analysis
The worker already logs the delivery id and the outcome. The attempt count is on
the job record but is not in the log line.

## Recommended action
Add the attempt to the existing log line, after the delivery id.

## Suggested reply
Queued for the next pass, after the delay cap is in.
""",
)


def decision_report(day: str, body: str) -> None:
    year, month, date = day.split("-")
    write(NOTES / "decisions" / year / month / f"{date}.md", body)


decision_report(
    "2026-11-28",
    """# Colleague decisions - 2026-11-28

## Ada Lovelace
**Headline:** Retry queue lands behind a flag first.
- **Decided:** Ship the retry queue behind `RetryQueueEnabled`, on for the sandbox tenant only. [thread](https://acme.slack.com/archives/C0123ABCDEF/p1700000000000100)
- **Supported by:** Grace Hopper, Riley Chen
- **Opposed by:** Alan Turing

## Grace Hopper
**Headline:** The dead-letter view is the beta blocker.
- **Decided:** Hold the beta until the dead-letter list ships in the admin console. [thread](https://acme.slack.com/archives/C0123ABCDEF/p1700000000000200)
- **Supported by:** Katherine Johnson

## Riley Chen
**Headline:** Alert on ten failed deliveries, not one.
- **Deferred:** Raising the dead-letter alert threshold until the retry window is documented. [thread](https://acme.slack.com/archives/C0123ABCDEF/p1700000000000300)

## Not heard
- Katherine Johnson (on leave until Monday)

## Cross-cutting
The team agreed to pause new migrations until the beta checklist is written.
""",
)
decision_report(
    "2026-11-30",
    """# Colleague decisions - 2026-11-30

## Ada Lovelace
**Headline:** Latency panel moves to diagnostics.
- **Committed:** Put the per-route latency panel under Settings → Diagnostics rather than a new page. [thread](https://acme.slack.com/archives/C0123ABCDEF/p1700000000000400)
- **Supported by:** Riley Chen

## Alan Turing
**Headline:** SSO waits for the auth review.
- **Open:** Whether the admin console keeps the local operator account after SSO lands. [thread](https://acme.slack.com/archives/C0123ABCDEF/p1700000000000500)

## Cross-cutting
Owners agreed to close every stale review report before the Q4 review.
""",
)

# --- ghx, gh, and slackx stubs ----------------------------------------------
now = datetime.now(UTC)


def piece(hours_ago: float) -> str:
    return (now - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z")


PRS = [
    {
        "repo": "TomzxCode/agentic",
        "number": 21,
        "title": "Charge the retry queue with exponential backoff",
        "state": "OPEN",
        "isDraft": False,
        "reviewDecision": "CHANGES_REQUESTED",
        "updatedAt": piece(2),
        "createdAt": piece(50),
        "checks": {"state": "FAILURE"},
        "reviews": [
            {"author": {"login": "riley"}, "state": "CHANGES_REQUESTED"},
            {"author": {"login": "grace"}, "state": "APPROVED"},
        ],
        "reviewRequests": [{"login": "riley", "type": "User"}],
        "reviewThreads": {"open": 2, "total": 3},
        "mergeable": "MERGEABLE",
        "closingIssuesReferences": [{"number": 12}],
        "lastEditedAt": piece(3),
        "headCommittedAt": piece(2),
        "body": "Adds a retry queue with exponential backoff, capped at five minutes.",
        "timeline": [{"type": "ready_for_review", "createdAt": piece(48)}],
    },
    {
        "repo": "TomzxCode/agentic",
        "number": 19,
        "title": "Keep the repository filters between visits",
        "state": "OPEN",
        "isDraft": False,
        "reviewDecision": "APPROVED",
        "updatedAt": piece(7),
        "createdAt": piece(80),
        "checks": {"state": "SUCCESS"},
        "reviews": [
            {"author": {"login": "grace"}, "state": "APPROVED"},
            {"author": {"login": "alan"}, "state": "APPROVED"},
        ],
        "reviewRequests": [{"login": "grace", "type": "User"}],
        "reviewThreads": {"open": 1, "total": 4},
        "mergeable": "MERGEABLE",
        "closingIssuesReferences": [{"number": 12}],
        "lastEditedAt": piece(7),
        "headCommittedAt": piece(7),
        "body": "Stores the repository filters for the visit, so going back keeps them.",
        "timeline": [{"type": "ready_for_review", "createdAt": piece(78)}],
    },
    {
        "repo": "TomzxCode/agentic",
        "number": 18,
        "title": "Split the metrics job into collection and publishing",
        "state": "OPEN",
        "isDraft": True,
        "reviewDecision": "",
        "updatedAt": piece(20),
        "createdAt": piece(30),
        "checks": {"state": "PENDING"},
        "reviews": [],
        "reviewRequests": [],
        "reviewThreads": {"open": 0, "total": 0},
        "mergeable": "MERGEABLE",
        "closingIssuesReferences": [],
        "lastEditedAt": piece(20),
        "headCommittedAt": piece(20),
        "body": "Draft: separates collection from publishing so the API stops blocking.",
        "timeline": [],
    },
    {
        "repo": "TomzxCode/checkout-api",
        "number": 147,
        "title": "Expose per-call latency in the diagnostics output",
        "state": "OPEN",
        "isDraft": False,
        "reviewDecision": "REVIEW_REQUIRED",
        "updatedAt": piece(24),
        "createdAt": piece(70),
        "checks": {"state": "SUCCESS"},
        "reviews": [{"author": {"login": "grace"}, "state": "COMMENTED"}],
        "reviewRequests": [{"login": "riley", "type": "User"}],
        "reviewThreads": {"open": 1, "total": 2},
        "mergeable": "CONFLICTING",
        "closingIssuesReferences": [],
        "lastEditedAt": piece(26),
        "headCommittedAt": piece(24),
        "body": "Records a per-route timing summary and exposes it in diagnostics.",
        "timeline": [{"type": "ready_for_review", "createdAt": piece(68)}],
    },
    {
        "repo": "TomzxCode/checkout-api",
        "number": 145,
        "title": "Fall back to the CLI when the RPC server is down",
        "state": "OPEN",
        "isDraft": False,
        "reviewDecision": "APPROVED",
        "updatedAt": piece(48),
        "createdAt": piece(120),
        "checks": {"state": "SUCCESS"},
        "reviews": [{"author": {"login": "riley"}, "state": "APPROVED"}],
        "reviewRequests": [],
        "reviewThreads": {"open": 0, "total": 1},
        "mergeable": "MERGEABLE",
        "closingIssuesReferences": [],
        "lastEditedAt": piece(48),
        "headCommittedAt": piece(48),
        "body": "Falls back to the CLI transport when the RPC server cannot be reached.",
        "timeline": [{"type": "ready_for_review", "createdAt": piece(118)}],
    },
    {
        "repo": "TomzxCode/checkout-api",
        "number": 144,
        "title": "Reduce the webhook payload size",
        "state": "OPEN",
        "isDraft": False,
        "reviewDecision": "",
        "updatedAt": piece(30),
        "createdAt": piece(72),
        "checks": {"state": "SUCCESS"},
        "reviews": [],
        "reviewRequests": [{"login": "grace", "type": "User"}],
        "reviewThreads": {"open": 0, "total": 0},
        "mergeable": "MERGEABLE",
        "closingIssuesReferences": [],
        "lastEditedAt": piece(30),
        "headCommittedAt": piece(30),
        "body": "Drops the unused fields from the webhook payload and documents the remaining ones.",
        "timeline": [{"type": "ready_for_review", "createdAt": piece(70)}],
    },
]

GHX = (
    """#!/usr/bin/env python3
import json
import sys

PRS = json.loads(r\"\"\""""
    + json.dumps(PRS)
    + """\"\"\")


def option(args, name):
    try:
        return args[args.index(name) + 1]
    except (ValueError, IndexError):
        return ""


def repos(args):
    return [args[i + 1] for i, value in enumerate(args) if value == "--repo"]


def record(pr):
    data = dict(pr)
    data.pop("repo", None)
    data["author"] = {"login": "ada"}
    data["url"] = f"https://github.com/{pr['repo']}/pull/{pr['number']}"
    return data


args = sys.argv[1:]
if args[:2] == ["pr", "list"]:
    wanted = repos(args)
    out = {repo: [record(pr) for pr in PRS if pr["repo"] == repo] for repo in wanted}
    print(json.dumps(out))
elif args[:2] == ["pr", "view"]:
    number = int(args[2])
    repo = repos(args)[0]
    found = [pr for pr in PRS if pr["repo"] == repo and pr["number"] == number]
    if found:
        item = record(found[0])
        item["state"] = "OPEN"
        print(json.dumps(item))
    else:
        sys.exit(1)
elif args[:2] == ["issue", "view"]:
    number = int(args[2])
    repo = repos(args)[0]
    print(json.dumps({
        "number": number,
        "title": "Repository view: keep the selected repository across visits",
        "state": "OPEN",
        "author": {"login": "grace"},
        "url": f"https://github.com/{repo}/issues/{number}",
        "body": "The repository detail page forgets which repository was selected.",
        "labels": [{"name": "frontend"}],
    }))
elif args[:2] == ["repo", "list"]:
    print(json.dumps([
        {"nameWithOwner": "TomzxCode/agentic", "cachedAt": "2026-12-02T06:00:00Z"},
        {"nameWithOwner": "TomzxCode/checkout-api", "cachedAt": "2026-12-02T06:00:00Z"},
    ]))
else:
    print("[]")
"""
)

GH = """#!/usr/bin/env python3
import datetime as dt
import json
import sys

now = dt.datetime.now(dt.UTC)


def ago(**kwargs):
    return (now - dt.timedelta(**kwargs)).isoformat().replace("+00:00", "Z")


issues = [
    {"number": 118, "createdAt": ago(days=20), "closedAt": ago(days=8)},
    {"number": 121, "createdAt": ago(days=35), "closedAt": ago(days=12)},
    {"number": 124, "createdAt": ago(days=50), "closedAt": ago(days=30)},
    {"number": 129, "createdAt": ago(days=9), "closedAt": ago(days=2)},
]

pulls = [
    {
        "number": 19,
        "createdAt": ago(days=30),
        "updatedAt": ago(days=2),
        "mergedAt": ago(days=2),
        "reviews": {"nodes": [{"author": {"login": "grace"}, "state": "APPROVED", "submittedAt": ago(days=3)}]},
        "timelineItems": {"nodes": [{"createdAt": ago(days=5), "requestedReviewer": {"login": "grace"}}]},
    },
    {
        "number": 21,
        "createdAt": ago(days=28),
        "updatedAt": ago(days=6),
        "mergedAt": ago(days=6),
        "reviews": {"nodes": [{"author": {"login": "riley"}, "state": "APPROVED", "submittedAt": ago(days=7)}]},
        "timelineItems": {"nodes": [{"createdAt": ago(days=9), "requestedReviewer": {"login": "riley"}}]},
    },
    {
        "number": 142,
        "createdAt": ago(days=15),
        "updatedAt": ago(days=1),
        "mergedAt": ago(days=1),
        "reviews": {"nodes": [{"author": {"login": "grace"}, "state": "APPROVED", "submittedAt": ago(days=2)}]},
        "timelineItems": {"nodes": [{"createdAt": ago(days=4), "requestedReviewer": {"login": "grace"}}]},
    },
    {
        "number": 147,
        "createdAt": ago(days=70),
        "updatedAt": ago(days=40),
        "mergedAt": ago(days=40),
        "reviews": {"nodes": [{"author": {"login": "riley"}, "state": "APPROVED", "submittedAt": ago(days=41)}]},
        "timelineItems": {"nodes": [{"createdAt": ago(days=43), "requestedReviewer": {"login": "riley"}}]},
    },
]


def connection(nodes):
    return {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}


args = sys.argv[1:]
if args[:2] == ["api", "graphql"]:
    print(json.dumps({"data": {"repository": {
        "issues": connection(issues),
        "pullRequests": connection(pulls),
    }}}))
elif args[:2] == ["config", "get"]:
    print("ada")
else:
    print("")
"""

SLACKX = """#!/usr/bin/env python3
import json

messages = [
    {
        "ts": "1700000000.000100",
        "thread_ts": "1700000000.000100",
        "text": (
            "The retry queue paged us twice last night. The backoff works, "
            "but the dead-letter alert fires too early."
        ),
        "user": "U0RILEY",
        "user_name": "riley",
    },
    {
        "ts": "1700000000.000200",
        "thread_ts": "1700000000.000100",
        "text": "Let's raise the alert threshold to ten failed deliveries and write down the retry window.",
        "user": "U0ADA",
        "user_name": "ada",
        "is_thread_reply": True,
    },
    {
        "ts": "1700000000.000300",
        "thread_ts": "1700000000.000100",
        "text": "I'll add it to the handoff template.",
        "user": "U0RILEY",
        "user_name": "riley",
        "is_thread_reply": True,
    },
    {
        "ts": "1700000000.000400",
        "thread_ts": "1700000000.000400",
        "text": (
            "Can someone check the beta migration order before Friday? "
            "The checklist still lists the old table names."
        ),
        "user": "U0KATHERINE",
        "user_name": "katherine",
    },
    {
        "ts": "1700000000.000500",
        "thread_ts": "1700000000.000400",
        "text": "On it. I'll compare it with the schema dump and post the diff here.",
        "user": "U0GRACE",
        "user_name": "grace",
        "is_thread_reply": True,
    },
    {
        "ts": "1700000000.000600",
        "text": "Reminder: the Q4 reliability report is due Monday.",
        "user": "U0ADA",
        "user_name": "ada",
    },
]

print(
    json.dumps(
        {
            "channel": "C0123ABCDEF",
            "channel_name": "help-ml-infrastructure",
            "message_count": len(messages),
            "messages": messages,
        }
    )
)
"""

for name, content in (("ghx", GHX), ("gh", GH), ("slackx", SLACKX)):
    path = BIN / name
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)

# --- graph and webhook rows, which need the running API ---------------------
server_env = os.environ.copy()
server_env["PATH"] = f"{BIN}:{server_env.get('PATH', '')}"
server = Path(sys.executable).parent / "agentic-server"
log_path = DEMO / "server.log"
log = log_path.open("w")
process = subprocess.Popen(
    [str(server), "serve", "--host", "127.0.0.1", "--port", str(PORT)],
    env=server_env,
    stdout=log,
    stderr=subprocess.STDOUT,
)

base = f"http://127.0.0.1:{PORT}"
try:
    for _ in range(60):
        try:
            if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    else:
        raise SystemExit(f"demo server did not start; see {log_path}")

    client = httpx.Client(base_url=base, timeout=30)
    graph = client.post(
        "/api/graphs",
        json={
            "name": "Release the beta",
            "description": "Smoke-test the build, then open the release task.",
            "definition": {
                "nodes": [
                    {
                        "id": "smoke",
                        "kind": "shell",
                        "title": "Smoke test the build",
                        "position": {"x": 40, "y": 40},
                        "script": 'echo "smoke tests passed"\necho "12 routes checked"',
                    }
                ],
                "edges": [],
            },
        },
    )
    graph.raise_for_status()
    graph_id = graph.json()["id"]

    client.post(
        "/api/graphs",
        json={
            "name": "Triage incoming bugs",
            "description": "Ask an agent to classify a bug report, then wait for a person to approve the label.",
            "definition": {
                "nodes": [
                    {
                        "id": "classify",
                        "kind": "run",
                        "title": "Classify the report",
                        "position": {"x": 40, "y": 40},
                        "promptTemplate": "Classify this bug report and propose a component and severity.",
                    },
                    {
                        "id": "approve",
                        "kind": "form",
                        "title": "Approve the label",
                        "position": {"x": 320, "y": 40},
                        "fields": [
                            {"id": "component", "title": "Component", "type": "text", "required": True},
                            {
                                "id": "severity",
                                "title": "Severity",
                                "type": "select",
                                "options": ["low", "medium", "high"],
                            },
                        ],
                    },
                ],
                "edges": [],
            },
        },
    ).raise_for_status()

    client.post(f"/api/graphs/{graph_id}/run").raise_for_status()

    endpoint = client.post(
        "/api/webhooks/endpoints",
        json={
            "name": "Deploy notifications",
            "description": "Generic JSON sender from the deploy pipeline.",
            "kind": "generic",
            "secret": "demo-secret",
        },
    )
    endpoint.raise_for_status()
    endpoint_id = endpoint.json()["id"]
    client.post(
        f"/api/webhooks/endpoints/{endpoint_id}/subscriptions",
        json={
            "graph_id": graph_id,
            "name": "Release the beta",
            "events": ["deploy"],
            "filters": [{"path": "environment", "equals": "production"}],
        },
    ).raise_for_status()
    client.post(
        f"/api/hooks/{endpoint_id}?event=deploy&secret=demo-secret",
        json={"environment": "production", "version": "1.8.0", "commit": "a1b2c3d"},
    ).raise_for_status()
    client.post(
        "/api/webhooks/endpoints",
        json={
            "name": "GitHub pull requests",
            "description": "GitHub's webhook format for the review queue.",
            "kind": "github",
            "secret": "demo-secret",
        },
    ).raise_for_status()

    time.sleep(1.5)
    # The graph runs create real tasks. Archive them so the task list stays
    # readable in the screenshots.
    for task in client.get("/api/tasks").json():
        if task["title"].startswith("[Graph]"):
            client.patch(f"/api/tasks/{task['id']}", json={"status": "archived", "title": "Release the beta"})
finally:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
    log.close()

print(f"Demo seeded at {DEMO}")
print(f"Main task: {main_task_id}")
print()
print("Start it with:")
print(f"  PATH={BIN}:$PATH AGENTIC_DATA_DIR={DEMO} \\")
print(f"  AGENTIC_SDLC_DIR={SDLC} AGENTIC_NOTES_DIR={NOTES} \\")
print(f"  AGENTIC_WORKTREE_ROOT={WORKTREES} AGENTIC_GITHUB_LOGIN=ada \\")
print(f"  uv run --no-sync agentic-server serve --port {PORT}")
print()
print("Then capture the screenshots with:")
print(f"  DEMO_URL=http://127.0.0.1:{PORT} node scripts/docs_screenshots.mjs")

if args.serve:
    os.execvpe(str(server), [str(server), "serve", "--host", "127.0.0.1", "--port", str(PORT)], server_env)
