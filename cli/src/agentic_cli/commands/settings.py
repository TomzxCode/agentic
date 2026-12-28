"""CLI commands."""

from __future__ import annotations

from typing import Any

from cyclopts import App

from .. import runtime
from ..runtime import (
    emit,
    safe,
)

settings_app = App(name="settings", help="Read and update app settings.")


def register(app: App) -> None:
    app.command(settings_app)


@settings_app.command(name="get")
@safe
def settings_get() -> str:
    """Show effective settings and their overrides."""
    with runtime._client() as client:
        settings = client.get_settings()
    effective = settings["effective"]
    text = "\n".join(f"{key} = {value!r}" for key, value in effective.items())
    return emit(settings, text)


@settings_app.command(name="refresh-status")
@safe
def settings_refresh_status() -> str:
    """Show when the background refresh job last ran for each source."""
    with runtime._client() as client:
        status = client.refresh_status()
    sources = status.get("sources") or {}
    lines = [
        f"{source}: {entry.get('last_run_at') or 'never'}  ({entry.get('refreshed', 0)} refreshed, "
        f"{entry.get('refreshed_24h', 0)} in the last 24h)"
        for source, entry in sources.items()
    ]
    return emit(status, "\n".join(lines) or "no background runs recorded")


@settings_app.command(name="set")
@safe
def settings_set(
    openchamber_url: str | None = None,
    openchamber_session_path: str | None = None,
    terminal_url_template: str | None = None,
    slack_refresh_policy: str | None = None,
    github_refresh_policy: str | None = None,
    gitlab_refresh_policy: str | None = None,
    gitea_refresh_policy: str | None = None,
    bitbucket_refresh_policy: str | None = None,
    azure_devops_refresh_policy: str | None = None,
    jira_refresh_policy: str | None = None,
    linear_refresh_policy: str | None = None,
    ghx_backend: str | None = None,
    ghx_rpc_url: str | None = None,
    ghx_rpc_token: str | None = None,
    slackx_backend: str | None = None,
    slackx_rpc_url: str | None = None,
    slackx_rpc_token: str | None = None,
    task_statuses: str | None = None,
) -> str:
    """Override settings (empty disables a link or a source's refresh; policies look like 1d=1h,7d=6h,30d=1d,*=7d).

    The ghx and slackx backends decide how the server runs those tools: "cli"
    spawns the binary per call, "rpc" calls its JSON-RPC server instead (URL is
    the server's base; the endpoint is <url>/rpc), and "managed" starts the
    tool's serve process with the server and calls it, so no URL is needed.
    task_statuses is the JSON status list (value, label, emoji, closed), in
    display order.
    """
    values: dict[str, Any] = {
        "openchamber_url": openchamber_url,
        "openchamber_session_path": openchamber_session_path,
        "terminal_url_template": terminal_url_template,
        "slack_refresh_policy": slack_refresh_policy,
        "github_refresh_policy": github_refresh_policy,
        "gitlab_refresh_policy": gitlab_refresh_policy,
        "gitea_refresh_policy": gitea_refresh_policy,
        "bitbucket_refresh_policy": bitbucket_refresh_policy,
        "azure_devops_refresh_policy": azure_devops_refresh_policy,
        "jira_refresh_policy": jira_refresh_policy,
        "linear_refresh_policy": linear_refresh_policy,
        "ghx_backend": ghx_backend,
        "ghx_rpc_url": ghx_rpc_url,
        "ghx_rpc_token": ghx_rpc_token,
        "slackx_backend": slackx_backend,
        "slackx_rpc_url": slackx_rpc_url,
        "slackx_rpc_token": slackx_rpc_token,
        "task_statuses": task_statuses,
    }
    with runtime._client() as client:
        settings = client.update_settings(**values)
    effective = settings["effective"]
    text = "\n".join(f"{key} = {value!r}" for key, value in effective.items())
    return emit(settings, text)
