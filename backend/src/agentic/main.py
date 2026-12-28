"""FastAPI application."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

import structlog
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from saq.web.starlette import saq_web
from scalar_fastapi import Theme, add_scalar_reference
from sqlmodel import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from .agents.harnesses import backfill_task_executors, seed_harnesses
from .agents.pool import pool
from .auth import AuthMiddleware
from .config import settings
from .db import create_db_and_tables, engine
from .debug import DebugMiddleware, recent_cli_calls, recent_requests
from .events import bus
from .graphs import reconcile_graph_executions
from .graphs import scheduler_loop as graph_scheduler_loop
from .graphs import shutdown as graphs_shutdown
from .jobs import close_queue, get_queue, reconcile_runs
from .log_setup import configure_logging
from .provenance import ProvenanceMiddleware
from .request_logging import RequestErrorMiddleware, configure_request_logging
from .review_queue import load_metadata_cache, save_metadata_cache
from .routers import (
    agent_runs,
    agent_streams,
    auth,
    changes,
    checklists,
    decisions,
    events,
    feedback,
    fs,
    gantt,
    github,
    graph,
    harnesses,
    inbox,
    items,
    metrics,
    my_pulls,
    on_call,
    operations,
    page_visits,
    people,
    process,
    projects,
    providers,
    repositories,
    reviews,
    schedules,
    sessions,
    slack,
    stack,
    task_dependencies,
    task_items,
    task_views,
    task_writes,
    tasks,
    webhooks,
    worktrees,
)
from .routers import (
    graphs as graphs_router,
)
from .routers import settings as settings_router
from .routers import tags as tags_router
from .rpc.server import add_rpc_routes
from .schedules import reconcile_scheduled_runs, scheduler_loop
from .services.managed_tools import managed_tools
from .services.projects import ensure_tasks_have_project

log = structlog.get_logger(__name__)
configure_logging()
configure_request_logging()

if TYPE_CHECKING:
    from .ghx_cache import CacheReport


def _refresh_due_once() -> dict:
    """Run one pass of the refresh policy in a worker thread (slackx/ghx block).

    Opens its own session so the blocking fetches never touch the event loop's
    connection. ``refresh_due_items`` records each source's outcome, which is
    what the Settings page shows.
    """
    from .refresh import policies_from_settings
    from .routers.items import refresh_due_items
    from .settings_store import get_settings

    with Session(engine) as session:
        policies = policies_from_settings(get_settings(session))
        if not any(text.strip() for text in policies.values()):
            return {"refreshed": 0}
        return refresh_due_items(session, policies)


async def _refresh_due_forever() -> None:
    """Tick on a timer and refresh the items the policy says are due."""
    tick = settings.item_refresh_tick
    if tick <= 0:
        return
    while True:
        await asyncio.sleep(tick)
        try:
            result = await asyncio.to_thread(_refresh_due_once)
        except Exception as exc:  # noqa: BLE001
            log.warning("item refresh tick failed", error=str(exc))
            continue
        if result.get("refreshed"):
            log.info("refreshed due items", refreshed=result["refreshed"])


def _auto_record_changes_once() -> int:
    """Record changes for authored, task-linked merged PRs the store already holds.

    A merge an earlier process observed (or that predates this feature) would
    otherwise wait for its item's next refresh, leaving the metrics short of a
    change that already landed. Opens its own session, like the refresh pass.
    """
    from .auto_changes import record_merged_pr_changes

    with Session(engine) as session:
        return len(record_merged_pr_changes(session))


def _ghx_cache_once() -> CacheReport | dict[str, object]:
    """Run the ghx cache refresh when its cadence says it is due (ghx blocks).

    Every page reads the cache this pass keeps current; the Settings button
    runs the same pass by hand. The pass also rescans the review requests, so
    the stored set matches the cache it just wrote. Opens its own session so
    the subprocess waits never touch the event loop's connection.
    """
    from .ghx_cache import run_due_ghx_cache_refresh

    with Session(engine) as session:
        return run_due_ghx_cache_refresh(session)


async def _ghx_cache_forever() -> None:
    """Tick on a timer and keep the registered repositories' ghx caches current."""
    tick = settings.ghx_cache_tick
    if tick <= 0:
        return
    while True:
        await asyncio.sleep(tick)
        try:
            result = await asyncio.to_thread(_ghx_cache_once)
        except Exception as exc:  # noqa: BLE001
            log.warning("ghx cache tick failed", error=str(exc))
            continue
        if result.get("refreshed"):
            log.info("refreshed ghx caches", refreshed=result["refreshed"], failed=result.get("failed", 0))


def _review_auto_poke_once() -> dict[str, int | str | None]:
    """Poke the reviewers whose auto-poke schedule says a round is due.

    Opens its own session, like the other background passes, so the Slack DM
    calls never touch the event loop's connection.
    """
    from .review_auto_poke import run_auto_poke_once

    with Session(engine) as session:
        return run_auto_poke_once(session)


async def _review_auto_poke_forever() -> None:
    """Tick on a timer and send the auto-pokes that have come due."""
    tick = settings.review_auto_poke_tick
    if tick <= 0:
        return
    while True:
        await asyncio.sleep(tick)
        try:
            result = await asyncio.to_thread(_review_auto_poke_once)
        except Exception as exc:  # noqa: BLE001
            log.warning("review auto-poke tick failed", error=str(exc))
            continue
        if result.get("poked"):
            log.info("auto-poked reviewers", poked=result["poked"], failed=result.get("failed", 0))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Sync endpoints run in the threadpool; binding the loop lets them wake SSE
    # subscribers (the tray's stack stream) without blocking it.
    bus.bind_loop(asyncio.get_running_loop())
    create_db_and_tables()
    # Reuse the GitHub lookups the previous process left behind, so the first
    # review page load after a restart does not fetch every pull request again.
    restored = load_metadata_cache()
    if restored:
        log.info("restored review metadata cache", entries=restored)
    with Session(engine) as session:
        seed_harnesses(session)
        assigned = ensure_tasks_have_project(session)
        backfill_task_executors(session)
    if assigned:
        log.info("assigned unassigned tasks to the Default project", count=assigned)
    # Connect the run queue and fail any run left behind by a previous process.
    await get_queue()
    await reconcile_runs()
    # A scheduled run executes in this process, so any left running by a
    # previous process is gone.
    reconcile_scheduled_runs()
    # The graph executor walks its DAG in this process too.
    reconcile_graph_executions()
    # Record the merged pull requests already on file, so the metrics do not
    # wait for each item's next refresh.
    recorded = await asyncio.to_thread(_auto_record_changes_once)
    if recorded:
        log.info("recorded changes for merged pull requests at startup", count=recorded)
    # Re-fetch Slack/GitHub items on the configured schedule.
    refresh_task = asyncio.create_task(_refresh_due_forever())
    # Keep the ghx caches the pages read current, and rescan the review requests
    # after each pass. The Settings button runs the same pass by hand.
    cache_task = asyncio.create_task(_ghx_cache_forever())
    # DM the reviewers of the user's unreviewed pull requests on their schedule.
    auto_poke_task = asyncio.create_task(_review_auto_poke_forever())
    # Fire the user-defined scheduled tasks whose time has come.
    schedule_task = asyncio.create_task(scheduler_loop())
    # Fire the execution graphs whose cron time has come.
    graph_schedule_task = asyncio.create_task(graph_scheduler_loop())
    # Hold an ACP session for the default harness so the task view can list its
    # model choices without spawning it. Best effort: an unavailable harness
    # retries in the background and never delays startup.
    if settings.warm_harness_session:
        pool.start()
    # Start managed ghx/slackx serve-mode processes tied to this server.
    managed_tools.start()
    log.info("agentic ready", data_dir=str(settings.data_dir))
    yield
    if settings.warm_harness_session:
        await pool.stop()
    managed_tools.stop()
    graphs_shutdown()
    refresh_task.cancel()
    cache_task.cancel()
    auto_poke_task.cancel()
    schedule_task.cancel()
    graph_schedule_task.cancel()
    with suppress(asyncio.CancelledError):
        await refresh_task
    with suppress(asyncio.CancelledError):
        await cache_task
    with suppress(asyncio.CancelledError):
        await auto_poke_task
    with suppress(asyncio.CancelledError):
        await schedule_task
    with suppress(asyncio.CancelledError):
        await graph_schedule_task
    # Persist the GitHub lookups so a restart picks them up instead of
    # re-fetching every pull request on the next page load.
    saved = save_metadata_cache()
    if saved:
        log.info("saved review metadata cache", entries=saved)
    await close_queue()
    bus.bind_loop(None)


app = FastAPI(title="Agentic", version="0.1.0", lifespan=lifespan, docs_url=None, redoc_url=None)

# Render the OpenAPI reference with Scalar at /docs (Swagger UI and ReDoc are off).
add_scalar_reference(app, route="/docs", theme=Theme.SATURN, scalar_favicon_url="/favicon.svg", telemetry=False)


@app.get("/redoc", include_in_schema=False)
def redoc_removed() -> None:
    """ReDoc is no longer served; the reference lives at /docs."""
    raise HTTPException(status_code=404, detail="ReDoc is not served; see /docs")


# Authentication wraps the router and sits inside CORS, so preflights are
# answered and 401/503 responses still carry CORS headers.
app.add_middleware(AuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Log why a request failed; the access line only carries the status.
app.add_middleware(RequestErrorMiddleware)

# Records each mutating request (client + actor) and exposes the context to handlers.
app.add_middleware(ProvenanceMiddleware)

# Expose per-request timing and database query counts for the web UI debug bar.
app.add_middleware(DebugMiddleware)


@app.get("/api/debug/requests")
def debug_requests() -> list[dict]:
    return recent_requests()


@app.get("/api/debug/cli")
@app.get("/api/debug/cli-calls")
@app.get("/api/debug/cli_calls")
@app.get("/api/debug/rpc")
@app.get("/api/debug/rpc-calls")
@app.get("/api/debug/rpc_calls")
def debug_cli_calls() -> list[dict]:
    return recent_cli_calls()


for module in (
    repositories,
    projects,
    auth,
    items,
    tasks,
    task_items,
    task_dependencies,
    task_views,
    task_writes,
    worktrees,
    harnesses,
    agent_runs,
    agent_streams,
    sessions,
    changes,
    checklists,
    events,
    inbox,
    metrics,
    my_pulls,
    on_call,
    operations,
    page_visits,
    process,
    providers,
    settings_router,
    fs,
    github,
    gantt,
    graph,
    tags_router,
    people,
    slack,
    stack,
    reviews,
    feedback,
    decisions,
    schedules,
    graphs_router,
    webhooks,
):
    app.include_router(module.router)

# Recorded sessions are also addressed by the agent's own session id, so a
# client that starts from a session reads its tasks in one call.
app.include_router(sessions.lookup_router)
# The task- and item-side people links are mounted at their natural paths.
app.include_router(people.link_router)
# Inbound webhook entry points live outside /api/webhooks, at /api/hooks.
app.include_router(webhooks.hook_router)


# JSON-RPC 2.0 endpoint (mirrors ghx/slackx): POST /rpc.
add_rpc_routes(
    app,
    api_base_url=None,
    token=settings.rpc_token or None,
    allow_exec=settings.rpc_allow_exec,
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "agentic"}


class _LiveQueueRegistry:
    """Point the SAQ web UI at the process-wide queue before each request.

    ``saq_web`` captures the queues it is given in a module global, but the app
    builds its queue lazily (and the test suite rebuilds it per test), so the
    live queue is resolved per request rather than wired once at import.
    """

    def __init__(self, inner: ASGIApp) -> None:
        self._inner = inner

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            from saq.web import starlette as saq_starlette

            queue = await get_queue()
            saq_starlette.QUEUES[queue.name] = queue
        await self._inner(scope, receive, send)


def _mount_saq_monitor() -> None:
    """Serve the SAQ run-queue monitor at /saq (a read/retry/abort view)."""

    # The Mount below only matches "/saq/..." (its regex is ^/saq/), so the bare
    # "/saq" would otherwise fall through to the SPA catch-all and render blank.
    @app.get("/saq", include_in_schema=False)
    def saq_redirect() -> RedirectResponse:
        return RedirectResponse(url="/saq/")

    app.mount("/saq", _LiveQueueRegistry(saq_web("/saq", queues=[])), name="saq")


def _mount_frontend() -> None:
    static_dir = settings.static_dir
    if not (static_dir / "index.html").exists():
        log.info("frontend build not found; API only", static_dir=str(static_dir))
        return
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")
    if (static_dir / "icons").is_dir():
        app.mount("/icons", StaticFiles(directory=static_dir / "icons"), name="icons")

    @app.get("/{full_path:path}")
    async def spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (static_dir / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(static_dir.resolve())):
            return FileResponse(candidate)
        return FileResponse(static_dir / "index.html")


_mount_saq_monitor()
_mount_frontend()
