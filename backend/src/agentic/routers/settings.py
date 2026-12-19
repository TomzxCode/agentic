"""App settings that override environment defaults (session links, refresh)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from ..db import get_session
from ..diagnostics import collect_diagnostics
from ..ghx_cache import cache_interval, run_ghx_cache_refresh
from ..refresh import POLICY_SETTING_KEYS, PolicyError, describe_policy, parse_policy
from ..review_auto_poke import parse_auto_poke
from ..review_messages import validate_message_template
from ..review_scan import slo_interval
from ..schemas.settings import (
    DiagnosticsRead,
    GhxCacheStatusRead,
    ManagedToolRead,
    RefreshPolicyPreview,
    RefreshPolicyPreviewRequest,
    RefreshStatusRead,
    SettingsRead,
    SettingsUpdate,
    ToolRestartRead,
)
from ..services.managed_tools import SERVE_PORTS, managed_tools
from ..settings_store import (
    env_defaults,
    get_ghx_cache_status,
    get_overrides,
    get_refresh_status,
    get_settings,
    parse_agent_prompts,
    update_settings,
)
from ..task_statuses import ensure_statuses_removable, parse_task_statuses

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _read(session: Session) -> SettingsRead:
    return SettingsRead(
        effective=get_settings(session),
        overrides=get_overrides(session),
        defaults=env_defaults(),
        managed_tools=[ManagedToolRead(**status) for status in managed_tools.status()],
    )


@router.get("", response_model=SettingsRead)
def read_settings(session: Session = Depends(get_session)) -> SettingsRead:
    return _read(session)


@router.patch("", response_model=SettingsRead)
def patch_settings(payload: SettingsUpdate, session: Session = Depends(get_session)) -> SettingsRead:
    values = payload.model_dump(exclude_unset=True)
    for key in POLICY_SETTING_KEYS.values():
        policy_text = values.get(key)
        if policy_text is None:
            continue
        try:
            parse_policy(policy_text)
        except PolicyError as exc:
            raise HTTPException(status_code=422, detail=f"{key}: {exc}") from exc
    cache_interval_text = values.get("ghx_cache_refresh_interval")
    if cache_interval_text is not None and cache_interval_text.strip() and cache_interval(cache_interval_text) is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "ghx_cache_refresh_interval: use a duration such as 15m, 1h or 1d, or leave it blank to stop refreshing"
            ),
        )
    scan_default = values.get("review_scan_default")
    if scan_default is not None and scan_default not in ("include", "exclude"):
        raise HTTPException(status_code=422, detail="review_scan_default: must be include or exclude")
    for key in ("ghx_backend", "slackx_backend"):
        backend = values.get(key)
        if backend is not None and backend not in ("cli", "rpc", "managed"):
            raise HTTPException(status_code=422, detail=f"{key}: must be cli, rpc or managed")
    for key in ("ghx_rpc_url", "slackx_rpc_url"):
        url = values.get(key)
        if url and not url.startswith(("http://", "https://")):
            raise HTTPException(status_code=422, detail=f"{key}: must be an http(s) URL")
    slo = values.get("review_slo")
    if slo is not None and slo.strip() and slo_interval(slo) is None:
        raise HTTPException(
            status_code=422,
            detail="review_slo: use a duration such as 8h or 1d, or leave it blank to turn it off",
        )
    nudge = values.get("review_nudge_slo")
    if nudge is not None and nudge.strip() and slo_interval(nudge) is None:
        raise HTTPException(
            status_code=422,
            detail="review_nudge_slo: use a duration such as 1h30m or 1d, or leave it blank to turn it off",
        )
    auto_poke = values.get("review_auto_poke")
    if auto_poke is not None and auto_poke.strip():
        try:
            parse_auto_poke(auto_poke)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"review_auto_poke: {exc}") from exc
    for key in ("review_auto_poke_message", "review_poke_message"):
        message = values.get(key)
        if message is None:
            continue
        try:
            validate_message_template(message)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"{key}: {exc}") from exc
    prompts = values.get("agent_prompts")
    if prompts is not None:
        try:
            parse_agent_prompts(prompts)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"agent_prompts: {exc}") from exc
    statuses_raw = values.get("task_statuses")
    if statuses_raw is not None:
        try:
            statuses = parse_task_statuses(statuses_raw)
            ensure_statuses_removable(session, statuses)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"task_statuses: {exc}") from exc
    update_settings(session, values)
    if any(key in values for key in ("ghx_backend", "slackx_backend")):
        # A switch to or from managed starts or stops the tool's serve process,
        # so the change applies without a restart.
        managed_tools.sync()
    return _read(session)


@router.post("/tools/{tool}/restart", response_model=ToolRestartRead)
def restart_tool(tool: str) -> ToolRestartRead:
    """Restart a tool's serve process, picking up a new binary or its config."""
    if tool not in SERVE_PORTS:
        raise HTTPException(status_code=404, detail=f"{tool}: no such tool")
    running = managed_tools.restart(tool)
    if running is None:
        raise HTTPException(status_code=409, detail=f"{tool}: not managed by this server")
    return ToolRestartRead(
        tool=tool,
        running=running,
        port=managed_tools.port(tool),
        url=managed_tools.url(tool),
    )


@router.post("/refresh-policy/preview", response_model=RefreshPolicyPreview)
def preview_refresh_policy(payload: RefreshPolicyPreviewRequest) -> RefreshPolicyPreview:
    """Parse a refresh policy so the UI can show its bands before saving."""
    try:
        return RefreshPolicyPreview.model_validate(describe_policy(payload.value))
    except PolicyError as exc:
        return RefreshPolicyPreview(valid=False, error=str(exc))


@router.get("/refresh-status", response_model=RefreshStatusRead)
def read_refresh_status(session: Session = Depends(get_session)) -> RefreshStatusRead:
    """When the background refresh job last ran for each source, and the ghx cache job."""
    return RefreshStatusRead(
        sources=get_refresh_status(session),
        ghx_cache=GhxCacheStatusRead.model_validate(get_ghx_cache_status(session)),
    )


@router.post("/ghx-cache/refresh", response_model=GhxCacheStatusRead)
def refresh_ghx_cache(session: Session = Depends(get_session)) -> GhxCacheStatusRead:
    """Refresh every registered repository's ghx cache now, ignoring the cadence.

    The scheduled pass runs in the background; this is the Settings page's
    button. It waits for the pass, so a repository ghx has never fully cached
    can make the request slow (it walks that repository's whole history), and a
    pass that refreshed anything also runs the review scan.
    """
    run_ghx_cache_refresh(session, origin="manual", force=True)
    return GhxCacheStatusRead.model_validate(get_ghx_cache_status(session))


@router.get("/diagnostics", response_model=DiagnosticsRead)
def read_diagnostics(session: Session = Depends(get_session)) -> DiagnosticsRead:
    """Presence and versions of the external tools and harnesses the app uses.

    Sync on purpose: FastAPI runs it in a worker thread, so the version probes
    never block the event loop.
    """
    return collect_diagnostics(session)


__all__ = ["router"]
