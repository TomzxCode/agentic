"""Issues and pull requests through any configured provider."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from ..config import settings
from ..crud import get_or_404
from ..db import get_session
from ..models.repositories import Repository
from ..schemas.providers import (
    ProviderComment,
    ProviderCommentRequest,
    ProviderInfo,
    ProviderIssueCreate,
    ProviderItemRead,
    ProviderRepoListing,
)
from ..services.providers import registry
from ..services.providers.base import (
    CAP_COMMENT_PULL,
    CAP_CREATE_ISSUE,
    CAP_ISSUES,
    CAP_PULLS,
    PULL_REQUEST,
    ItemRef,
    Provider,
    ProviderError,
    ProviderUnsupported,
    RemoteRef,
)
from .items_refresh import sync_repository_listing

router = APIRouter(prefix="/api/providers", tags=["providers"])


def _first_host(value: str, default: str) -> str:
    for part in value.split(","):
        host = part.strip().lower()
        if host:
            return host
    return default


def default_host(provider_name: str) -> str:
    if provider_name == "github":
        return _first_host(settings.github_hosts, "github.com")
    if provider_name == "gitlab":
        return _first_host(settings.gitlab_hosts, "gitlab.com")
    if provider_name == "gitea":
        return _first_host(settings.gitea_hosts, "gitea.com,codeberg.org")
    if provider_name == "bitbucket":
        return _first_host(settings.bitbucket_hosts, "bitbucket.org")
    if provider_name == "azure_devops":
        return _first_host(settings.azure_devops_hosts, "dev.azure.com")
    if provider_name == "jira":
        return _first_host(settings.jira_hosts, "atlassian.net")
    if provider_name == "linear":
        return "linear.app"
    return ""


def resolve_item_url(url: str | None) -> tuple[Provider, ItemRef]:
    """Resolve one issue/PR URL to its provider adapter and reference, or raise 400."""
    resolved = registry.provider_for_url(url)
    if resolved is None:
        raise HTTPException(status_code=400, detail="Not a supported issue or pull request URL")
    return resolved


def resolve_issue_provider(provider_name: str) -> Provider:
    try:
        return registry.get_provider(provider_name)
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def resolve_remote(
    session: Session,
    repository_id: str | None,
    provider_name: str | None,
    host: str | None,
    owner: str | None,
    repo: str | None,
) -> tuple[Provider, RemoteRef]:
    """Resolve a registered repository, or explicit coordinates, to a provider remote."""
    if repository_id:
        repository = get_or_404(session, Repository, repository_id, "Repository not found")
        remote = registry.parse_remote_url(repository.remote_url)
        if remote is None:
            raise HTTPException(status_code=400, detail="Repository has no supported issue provider remote")
        return registry.get_provider(remote.provider), remote
    if not provider_name or not owner or not repo:
        raise HTTPException(status_code=400, detail="Provide repository_id, or provider, owner and repo")
    provider = resolve_issue_provider(provider_name)
    if provider.name == "linear":
        raise HTTPException(status_code=400, detail="Linear issues are addressed by URL, not by repository")
    return provider, RemoteRef(
        provider=provider.name,
        host=(host or default_host(provider.name)).strip().lower(),
        owner=owner,
        repo=repo,
    )


def _require(provider: Provider, capability: str) -> None:
    try:
        registry.require_capability(provider, capability)
    except ProviderUnsupported as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=list[ProviderInfo])
def list_providers() -> list[ProviderInfo]:
    """The configured issue/PR providers and what each one supports."""
    return [
        ProviderInfo(
            name=provider.name,
            capabilities=sorted(provider.capabilities),
            hosts=list(registry.provider_hosts(provider.name)),
        )
        for provider in registry.all_providers()
    ]


@router.get("/item", response_model=ProviderItemRead)
def get_item(url: str) -> ProviderItemRead:
    """Fetch a single issue or pull request from any supported provider."""
    provider, ref = resolve_item_url(url)
    item = provider.fetch_item(ref)
    if item is None:
        raise HTTPException(status_code=502, detail=f"Could not read the {provider.name} issue or pull request")
    return ProviderItemRead.model_validate(item)


@router.get("/issues", response_model=list[ProviderItemRead])
def list_issues(
    repository_id: str | None = None,
    provider: str | None = None,
    host: str | None = None,
    owner: str | None = None,
    repo: str | None = None,
    state: str = "open",
    limit: int = 20,
    session: Session = Depends(get_session),
) -> list[ProviderItemRead]:
    """List a repository's issues from its provider."""
    provider_obj, remote = resolve_remote(session, repository_id, provider, host, owner, repo)
    _require(provider_obj, CAP_ISSUES)
    try:
        issues = provider_obj.list_issues(remote, state=state, limit=limit)
    except ProviderUnsupported as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if issues is None:
        raise HTTPException(status_code=502, detail=f"Could not read {provider_obj.name} issues")
    return [ProviderItemRead.model_validate(item) for item in issues]


@router.post("/issues", response_model=ProviderItemRead)
def create_issue(payload: ProviderIssueCreate, session: Session = Depends(get_session)) -> ProviderItemRead:
    """Create an issue in a repository on its provider."""
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="A title is required")
    provider, remote = resolve_remote(
        session, payload.repository_id, payload.provider, payload.host, payload.owner, payload.repo
    )
    _require(provider, CAP_CREATE_ISSUE)
    issue = provider.create_issue(remote, title, payload.body or "")
    if issue is None:
        raise HTTPException(status_code=502, detail=f"Could not create the {provider.name} issue")
    return ProviderItemRead.model_validate(issue)


@router.get("/repository", response_model=ProviderRepoListing)
def list_repository(
    repository_id: str | None = None,
    provider: str | None = None,
    host: str | None = None,
    owner: str | None = None,
    repo: str | None = None,
    state: str = "all",
    limit: int = 1000,
    session: Session = Depends(get_session),
) -> ProviderRepoListing:
    """List every issue and pull request of a repository from its provider."""
    provider_obj, remote = resolve_remote(session, repository_id, provider, host, owner, repo)
    _require(provider_obj, CAP_ISSUES)
    _require(provider_obj, CAP_PULLS)
    try:
        listing = provider_obj.list_repo_items(remote, state=state, limit=limit)
    except ProviderUnsupported as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if listing is None:
        raise HTTPException(status_code=502, detail=f"Could not read {provider_obj.name} issues and pull requests")
    items = list(listing.get("items") or [])
    sync_repository_listing(session, provider_obj.name, remote.host, remote.owner, remote.repo, items)
    return ProviderRepoListing(
        items=[ProviderItemRead.model_validate(item) for item in items],
        failed=list(listing.get("failed") or []),
    )


@router.post("/pull/comment", response_model=ProviderComment)
def comment_on_pull(payload: ProviderCommentRequest) -> ProviderComment:
    """Leave a top-level comment on a pull request from any provider that supports it."""
    provider, ref = resolve_item_url(payload.url)
    if ref.kind != PULL_REQUEST:
        raise HTTPException(status_code=400, detail="Not a pull request URL")
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="A comment body is required")
    _require(provider, CAP_COMMENT_PULL)
    error = provider.comment_pull(ref, body)
    if error is not None:
        raise HTTPException(status_code=502, detail=f"Could not comment on the pull request: {error}")
    return ProviderComment(url=payload.url)
