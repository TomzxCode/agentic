"""Pydantic request/response models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ManagedToolRead(BaseModel):
    """Where a managed tool's serve process answers, and whether it runs."""

    tool: str
    running: bool
    port: int
    url: str


class SettingsRead(BaseModel):
    effective: dict[str, str]
    overrides: dict[str, str]
    defaults: dict[str, str]
    # The tools this server runs itself, with the port each answers on. Item
    # links use those URLs, so the Settings page shows the port rather than
    # leaving it implicit in a URL.
    managed_tools: list[ManagedToolRead] = Field(default_factory=list)


class SettingsUpdate(BaseModel):
    github_login: str | None = None
    github_hosts: str | None = None
    gitlab_token: str | None = None
    gitlab_hosts: str | None = None
    gitea_token: str | None = None
    gitea_hosts: str | None = None
    bitbucket_username: str | None = None
    bitbucket_token: str | None = None
    bitbucket_hosts: str | None = None
    azure_devops_token: str | None = None
    azure_devops_hosts: str | None = None
    jira_email: str | None = None
    jira_token: str | None = None
    jira_hosts: str | None = None
    linear_token: str | None = None
    openchamber_url: str | None = None
    openchamber_session_path: str | None = None
    terminal_url_template: str | None = None
    editor_url_template: str | None = None
    # Base URLs of the ghx and slackx web UIs, used to link items into them.
    ghx_url: str | None = None
    slackx_url: str | None = None
    # How the server runs the ghx and slackx helper CLIs: "cli" spawns the
    # binary per call, "rpc" sends the same command lines to the tool's own
    # JSON-RPC server (`ghx rpc serve`, `slackx rpc serve`), and "managed"
    # starts that serve process from this server, which then supplies the
    # endpoint. For "rpc" the URL is the server's base (the endpoint is
    # <url>/rpc); a token is only needed when a server is bound beyond
    # loopback. Neither applies to "managed".
    ghx_backend: str | None = None
    ghx_rpc_url: str | None = None
    ghx_rpc_token: str | None = None
    slackx_backend: str | None = None
    slackx_rpc_url: str | None = None
    slackx_rpc_token: str | None = None
    slack_refresh_policy: str | None = None
    slack_user_id: str | None = None
    slack_bot_token: str | None = None
    slack_events_user_id: str | None = None
    slack_events_channel: str | None = None
    slack_notify_user_id: str | None = None
    github_refresh_policy: str | None = None
    gitlab_refresh_policy: str | None = None
    gitea_refresh_policy: str | None = None
    bitbucket_refresh_policy: str | None = None
    azure_devops_refresh_policy: str | None = None
    jira_refresh_policy: str | None = None
    linear_refresh_policy: str | None = None
    # How often the background job runs `ghx cache` ("15m", "1h"; empty
    # disables the scheduled pass). Pages read ghx's cache; the Refresh section
    # also has a button that runs one pass by hand.
    ghx_cache_refresh_interval: str | None = None
    # The review scan's default for a repository with no policy of its own
    # (include or exclude). The scan runs after each ghx cache refresh.
    review_scan_default: str | None = None
    # How long a pull request may await a review before the inbox flags it
    # ("1d", "8h"; empty disables it).
    review_slo: str | None = None
    # How long a pull request the user authored may wait without any review
    # before the inbox offers to poke its reviewers ("1h30m", "1d"; empty
    # disables it).
    review_nudge_slo: str | None = None
    # Ages since a pull request was last marked ready for review (or opened)
    # at which to DM its reviewers automatically, such as "24h,26h,28h",
    # "24h+1h" (aligned to the SLO), "24h+~1h" (after each poke), "now+1h"
    # (immediately, then hourly), or "next+1h" (the next boundary, then
    # hourly); empty disables it.
    review_auto_poke: str | None = None
    # The auto-poke message template; {link}, {url}, {title}, {slo}, {elapsed}.
    review_auto_poke_message: str | None = None
    # The manual poke message template, with the same variables.
    review_poke_message: str | None = None
    # A JSON list of user-defined agent prompts (kind, label, template).
    agent_prompts: str | None = None
    # A JSON list of task statuses (value, label, emoji, closed), in display order.
    task_statuses: str | None = None
    # The Slack channel the on-call view scans.
    on_call_channel: str | None = None
    # JSON blob of the on-call view's remaining configuration (frequency,
    # rotation start and end, created-task mapping).
    on_call_config: str | None = None


class ToolRestartRead(BaseModel):
    """The outcome of restarting a managed tool's serve process."""

    tool: str
    running: bool
    port: int
    url: str


class RefreshTierRead(BaseModel):
    """One band of a refresh policy: an age bound and its refresh interval."""

    max_age_seconds: float
    interval_seconds: float | None = None


class RefreshPolicyPreview(BaseModel):
    """A refresh policy parsed for display, or the error that stopped it."""

    valid: bool = True
    error: str | None = None
    enabled: bool = False
    tiers: list[RefreshTierRead] = []
    fallback_seconds: float | None = None


class RefreshPolicyPreviewRequest(BaseModel):
    value: str = ""


class RefreshDueItem(BaseModel):
    """One item the refresh runner considered."""

    item_id: str
    source: str
    title: str
    refreshed: bool = False
    error: str | None = None


class RefreshDueReport(BaseModel):
    """The outcome of a run over the items the refresh policy says are due."""

    checked: int = 0
    due: int = 0
    refreshed: int = 0
    failed: int = 0
    items: list[RefreshDueItem] = []


class RefreshSourceStatus(BaseModel):
    """When a source was last refreshed, how it went, and what triggered it."""

    last_run_at: datetime | None = None
    refreshed: int = 0
    failed: int = 0
    error: str | None = None
    origin: str | None = None
    # Items refreshed across the runs of the last 24 hours, from the stored history.
    refreshed_24h: int = 0


class GhxCacheStatusRead(BaseModel):
    """The outcome of the ghx cache job's last pass."""

    last_run_at: datetime | None = None
    refreshed: int = 0
    failed: int = 0
    skipped: int = 0
    error: str | None = None
    # "background" for the scheduled pass, "manual" for the force-refresh button.
    origin: str | None = None


class RefreshStatusRead(BaseModel):
    """Per-source background refresh status, keyed by source."""

    sources: dict[str, RefreshSourceStatus] = {}
    # The ghx cache job, which is not an item source but shares this section.
    ghx_cache: GhxCacheStatusRead = GhxCacheStatusRead()


class DependencyRead(BaseModel):
    """One external command the app may run and what probing it found."""

    id: str
    name: str
    command: str
    # "runtime" (the server's own interpreter), "tool" (a helper CLI), or
    # "harness" (an ACP agent command).
    category: str = "tool"
    required: bool = False
    purpose: str = ""
    present: bool = False
    path: str | None = None
    version: str | None = None
    error: str | None = None


class GhxHitRateRead(BaseModel):
    """How often one ghx retrieval was served from the local cache."""

    # A whole percentage; None when ghx recorded no retrieval of this kind.
    percent: int | None = None
    # The retrievals the percentage is computed over.
    retrievals: int = 0


class CachedRepositoryRead(BaseModel):
    """One repository in ghx's local cache."""

    repository: str
    issues: int = 0
    pull_requests: int = 0
    # For example "14d"; None when ghx has no cache metadata for the repository.
    cached_age: str | None = None
    status: str = ""
    # The cache hit rate per retrieval operation, as ghx reports it.
    issue_list: GhxHitRateRead = GhxHitRateRead()
    issue_view: GhxHitRateRead = GhxHitRateRead()
    pr_list: GhxHitRateRead = GhxHitRateRead()
    pr_view: GhxHitRateRead = GhxHitRateRead()


class GhxCacheRead(BaseModel):
    """The repositories ghx has cached, or why the listing failed."""

    available: bool = False
    error: str | None = None
    repositories: list[CachedRepositoryRead] = []


class SlackxCacheRead(BaseModel):
    """The counts and last-updated times in slackx's cache database."""

    available: bool = False
    error: str | None = None
    # Which Slack workspace's cache this is, and the database file it lives in.
    workspace: str | None = None
    db_path: str | None = None
    channel_count: int = 0
    user_count: int = 0
    thread_count: int = 0
    message_count: int = 0
    read_marker_count: int = 0
    channels_updated_at: datetime | None = None
    users_updated_at: datetime | None = None
    threads_updated_at: datetime | None = None


class DiagnosticsRead(BaseModel):
    """The result of probing every dependency the Diagnostics section lists."""

    dependencies: list[DependencyRead] = []
    ghx_cache: GhxCacheRead = GhxCacheRead()
    slackx_cache: SlackxCacheRead = SlackxCacheRead()
    checked_at: datetime
