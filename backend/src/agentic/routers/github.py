"""Issues and pull requests: legacy GitHub endpoints, provider-aware where useful."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, col, select

from ..crud import get_or_404, get_task_or_404
from ..db import get_session
from ..models.items import Association, SourceItem
from ..models.repositories import Repository
from ..parallel import run_parallel
from ..review_auto_poke import next_poke_at
from ..schemas.github import (
    GithubIssue,
    GithubIssueCreate,
    GithubPullComment,
    GithubPullCommentRequest,
    GithubPullPokeRequest,
    GithubRepoListing,
    GithubTaskIssue,
    GithubTaskLinks,
)
from ..schemas.items import ItemGithubReviewer, ItemGithubReviewers, ItemPoke
from ..schemas.my_pulls import MyPullRead
from ..services.github import (
    comment_github_pull_request,
    create_github_issue,
    fetch_github_pull_reviewers_with_record,
    fetch_pull_row,
    list_github_issues,
    list_github_repo_items,
    pull_row_from_record,
)
from ..services.providers import registry
from ..services.providers.base import (
    CAP_COMMENT_PULL,
    CAP_CREATE_ISSUE,
    CAP_ISSUES,
    CAP_PULLS,
    ISSUE,
    PULL_REQUEST,
    ItemRef,
    Provider,
    ProviderError,
    ProviderUnsupported,
    RemoteRef,
)
from ..settings_store import resolve_github_login
from .items_refresh import sync_repository_listing
from .providers import default_host, resolve_item_url
from .review_pokes import poke_pull_request_reviewer as send_pull_review_poke

router = APIRouter(prefix="/api/github", tags=["github"])


def _number(value: object) -> int | str:
    text = str(value)
    return int(text) if text.isdigit() else text


def _generic_pull_row(ref: ItemRef, item: dict | None) -> dict | None:
    """A provider-neutral pull request as a row the task view can render."""
    if item is None:
        return None
    return {
        "repository": f"{ref.owner}/{ref.repo}",
        "number": int(str(item.get("number") or ref.number)),
        "title": item.get("title") or "",
        "url": item.get("url") or ref.url,
        "state": str(item.get("state") or "").upper(),
        "draft": bool(item.get("is_draft")),
        "base_branch": str(item.get("base_branch") or ""),
        "head_branch": str(item.get("head_branch") or ""),
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "author": str(item.get("author") or ""),
    }


@router.get("/task/{task_id}", response_model=GithubTaskLinks)
def get_task_links(task_id: str, session: Session = Depends(get_session)) -> GithubTaskLinks:
    """The issues and pull requests a task links, with their current state.

    The task view's Issue and PR tabs list what the task links, so this reads
    each link's state in one request instead of making a view fetch one per
    item. A link whose read fails still appears with the fields the stored item
    carries, so the list never drops something the task links.
    """
    get_task_or_404(session, task_id)
    associations = session.exec(
        select(Association).where(Association.task_id == task_id).order_by(col(Association.created_at))
    ).all()
    item_ids = [association.item_id for association in associations]
    items = session.exec(select(SourceItem).where(col(SourceItem.id).in_(item_ids))).all() if item_ids else []
    by_id = {item.id: item for item in items}
    parsed_links: list[tuple[Provider, ItemRef, SourceItem]] = []
    seen: set[tuple[str, str, str, str, str, str]] = set()
    for item_id in item_ids:
        item = by_id.get(item_id)
        if item is None:
            continue
        resolved = registry.provider_for_url(item.url or "")
        if resolved is None:
            continue
        provider, parsed = resolved
        key = (
            parsed.provider,
            parsed.host.lower(),
            parsed.kind,
            parsed.owner.lower(),
            parsed.repo.lower(),
            str(parsed.number),
        )
        if key in seen:
            continue
        seen.add(key)
        parsed_links.append((provider, parsed, item))

    login = resolve_github_login(session)
    issue_links = [entry for entry in parsed_links if entry[1].kind == ISSUE]
    pull_links = [entry for entry in parsed_links if entry[1].kind == PULL_REQUEST]

    issue_calls = [
        lambda provider=provider, ref=parsed: provider.fetch_item(ref) for provider, parsed, _ in issue_links
    ]
    pull_calls = []
    for provider, parsed, _ in pull_links:
        if provider.name == "github":
            pull_calls.append(
                lambda parsed=parsed: fetch_pull_row(parsed.owner, parsed.repo, parsed.number, login, host=parsed.host)
            )
        else:
            pull_calls.append(
                lambda provider=provider, parsed=parsed: _generic_pull_row(parsed, provider.fetch_item(parsed))
            )
    results = run_parallel(issue_calls + pull_calls)

    issues: list[GithubTaskIssue] = []
    for (_provider, parsed, item), data in zip(issue_links, results[: len(issue_links)], strict=True):
        issues.append(
            GithubTaskIssue(
                number=_number((data or {}).get("number", parsed.number)),
                title=(data or {}).get("title") or item.title or "",
                url=(data or {}).get("url") or item.url or "",
                state=str((data or {}).get("state") or (item.metadata_json or {}).get("state") or "").upper(),
            )
        )

    pulls: list[dict] = []
    for (_provider, parsed, item), row in zip(pull_links, results[len(issue_links) :], strict=True):
        if row is not None:
            pulls.append(row)
            continue
        meta = item.metadata_json or {}
        pulls.append(
            {
                "repository": f"{parsed.owner}/{parsed.repo}",
                "number": _number(parsed.number),
                "title": item.title or "",
                "url": item.url or "",
                "state": str(meta.get("state") or "").upper(),
                "draft": bool(meta.get("is_draft")),
                # The stored item may predate the branch fields; a row without
                # them still lists, it just cannot show a stack.
                "base_branch": str(meta.get("base_branch") or ""),
                "head_branch": str(meta.get("head_branch") or ""),
            }
        )

    return GithubTaskLinks(
        issues=issues,
        pulls=[MyPullRead.model_validate(row) for row in pulls],
    )


@router.get("/issue", response_model=GithubIssue)
def get_issue(url: str) -> GithubIssue:
    """Fetch a single issue or PR from any supported provider URL."""
    provider, ref = resolve_item_url(url)
    issue = provider.fetch_item(ref)
    if issue is None:
        detail = (
            "Could not read the issue (is `ghx` installed and authenticated?)"
            if provider.name == "github"
            else f"Could not read the {provider.name} issue or pull request"
        )
        raise HTTPException(status_code=502, detail=detail)
    return GithubIssue.model_validate(issue)


def _pull_request_fields(url: str, *, github_only: bool = False) -> tuple[Provider, ItemRef]:
    """The provider and reference a pull request URL names, or a 400."""
    resolved = registry.provider_for_url(url)
    if resolved is None or resolved[1].kind != PULL_REQUEST:
        raise HTTPException(status_code=400, detail="Not a pull request URL")
    provider, ref = resolved
    if github_only and provider.name != "github":
        raise HTTPException(status_code=400, detail="Not a GitHub pull request URL")
    return provider, ref


@router.get("/pull/reviewers", response_model=ItemGithubReviewers)
def get_pull_request_reviewers(url: str, session: Session = Depends(get_session)) -> ItemGithubReviewers:
    """List a pull request's reviewers from its URL, read live through ``ghx``.

    The standalone pull request view has no stored item to address, so this is
    the item endpoint's read keyed by the URL instead. A read that could not run
    reports its error rather than reading as "no reviewers".
    """
    _, ref = _pull_request_fields(url, github_only=True)
    result = fetch_github_pull_reviewers_with_record(ref.owner, ref.repo, ref.number, host=ref.host)
    if result is None:
        return ItemGithubReviewers(
            error="Could not read this pull request's reviewers (is `ghx` installed and authenticated?)"
        )
    pull = pull_row_from_record(result.record, f"{ref.owner}/{ref.repo}")
    return ItemGithubReviewers(
        reviewers=[ItemGithubReviewer.model_validate(review) for review in result.reviewers],
        next_poke_at=next_poke_at(session, pull),
    )


@router.post("/pull/comment", response_model=GithubPullComment)
def comment_on_pull_request(payload: GithubPullCommentRequest) -> GithubPullComment:
    """Leave a top-level comment on a pull request, addressed by URL.

    The write goes through the provider adapter, which keeps GitHub's ghx path
    and adds the API providers. An empty body is rejected before any remote
    call, and a write that failed answers 502 with the reason rather than
    reading as posted.
    """
    provider, ref = _pull_request_fields(payload.url)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=400, detail="A comment body is required")
    if provider.name == "github":
        if ref.host == "github.com":
            error = comment_github_pull_request(ref.owner, ref.repo, ref.number, body)
        else:
            error = comment_github_pull_request(ref.owner, ref.repo, ref.number, body, host=ref.host)
    else:
        if CAP_COMMENT_PULL not in provider.capabilities:
            raise HTTPException(
                status_code=400,
                detail=f"{provider.name} does not support commenting on pull requests",
            )
        try:
            error = provider.comment_pull(ref, body)
        except ProviderUnsupported as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if error is not None:
        raise HTTPException(status_code=502, detail=f"Could not comment on the pull request: {error}")
    return GithubPullComment(url=payload.url)


@router.post("/pull/poke", response_model=ItemPoke)
def poke_reviewer_by_url(payload: GithubPullPokeRequest, session: Session = Depends(get_session)) -> ItemPoke:
    """Send a reviewer of a pull request a Slack message, addressed by URL."""
    _pull_request_fields(payload.url, github_only=True)
    return send_pull_review_poke(session, payload.url, payload.title, payload.login)


def _resolve_target(
    session: Session,
    repository_id: str | None,
    owner: str | None,
    repo: str | None,
) -> tuple[Provider, RemoteRef]:
    """Resolve a registered repository (or explicit owner/repo) to a provider remote."""
    if repository_id:
        repository = get_or_404(session, Repository, repository_id, "Repository not found")
        remote = registry.parse_remote_url(repository.remote_url)
        if remote is None:
            raise HTTPException(status_code=400, detail="Repository has no supported issue provider remote")
        try:
            return registry.get_provider(remote.provider), remote
        except ProviderError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not owner or not repo:
        raise HTTPException(status_code=400, detail="Provide repository_id, or owner and repo")
    return registry.get_provider("github"), RemoteRef(
        provider="github",
        host=default_host("github"),
        owner=owner,
        repo=repo,
    )


@router.post("/issues", response_model=GithubIssue)
def create_issue(payload: GithubIssueCreate, session: Session = Depends(get_session)) -> GithubIssue:
    """Create an issue from a task's title/description on the repository's provider."""
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="A title is required")
    provider, remote = _resolve_target(session, payload.repository_id, payload.owner, payload.repo)
    if provider.name == "github":
        if remote.host == "github.com":
            issue = create_github_issue(remote.owner, remote.repo, payload.title.strip(), payload.body or "")
        else:
            issue = create_github_issue(
                remote.owner, remote.repo, payload.title.strip(), payload.body or "", host=remote.host
            )
        failure = "Could not create the issue (is `gh` installed and authenticated?)"
    else:
        if CAP_CREATE_ISSUE not in provider.capabilities:
            raise HTTPException(
                status_code=400,
                detail=f"{provider.name} does not support creating issues",
            )
        try:
            issue = provider.create_issue(remote, payload.title.strip(), payload.body or "")
        except ProviderUnsupported as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        failure = f"Could not create the {provider.name} issue"
    if issue is None:
        raise HTTPException(status_code=502, detail=failure)
    return GithubIssue.model_validate(issue)


@router.get("/issues", response_model=list[GithubIssue])
def list_issues(
    repository_id: str | None = None,
    owner: str | None = None,
    repo: str | None = None,
    state: str = "open",
    limit: int = 20,
    session: Session = Depends(get_session),
) -> list[GithubIssue]:
    """List issues for a registered repository (or an explicit owner/repo)."""
    provider, remote = _resolve_target(session, repository_id, owner, repo)
    if provider.name == "github":
        if remote.host == "github.com":
            issues = list_github_issues(remote.owner, remote.repo, state=state, limit=limit)
        else:
            issues = list_github_issues(remote.owner, remote.repo, state=state, limit=limit, host=remote.host)
        failure = "Could not read GitHub issues (is `ghx` installed and authenticated?)"
    else:
        if CAP_ISSUES not in provider.capabilities:
            raise HTTPException(status_code=400, detail=f"{provider.name} does not support listing issues")
        try:
            issues = provider.list_issues(remote, state=state, limit=limit)
        except ProviderUnsupported as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        failure = f"Could not read {provider.name} issues"
    if issues is None:
        raise HTTPException(status_code=502, detail=failure)
    return [GithubIssue.model_validate(issue) for issue in issues]


@router.get("/repository", response_model=GithubRepoListing)
def list_repository(
    repository_id: str | None = None,
    owner: str | None = None,
    repo: str | None = None,
    state: str = "all",
    limit: int = 1000,
    session: Session = Depends(get_session),
) -> GithubRepoListing:
    """List every issue and pull request of a repository, all states by default.

    Backs the repository view, which shows the whole repository rather than only
    the items already associated to tasks. For GitHub the listing reads ghx's
    cache and never refreshes it: the background job does that
    (``ghx_cache.py``), so this read never waits on a delta fetch. Other
    providers read their API directly. The listing's state is written back onto
    the stored items it names, so the associated item is never read as older
    than the repository that shows it.
    """
    provider, remote = _resolve_target(session, repository_id, owner, repo)
    if provider.name == "github":
        if remote.host == "github.com":
            listing = list_github_repo_items(remote.owner, remote.repo, state=state, limit=limit)
        else:
            listing = list_github_repo_items(remote.owner, remote.repo, state=state, limit=limit, host=remote.host)
        failure = "Could not read GitHub issues (is `ghx` installed and authenticated?)"
    else:
        if CAP_ISSUES not in provider.capabilities or CAP_PULLS not in provider.capabilities:
            raise HTTPException(
                status_code=400,
                detail=f"{provider.name} does not list repository issues and pull requests",
            )
        try:
            listing = provider.list_repo_items(remote, state=state, limit=limit)
        except ProviderUnsupported as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        failure = f"Could not read {provider.name} issues and pull requests"
    if listing is None:
        raise HTTPException(status_code=502, detail=failure)
    items = list(listing.get("items") or [])
    sync_repository_listing(session, provider.name, remote.host, remote.owner, remote.repo, items)
    legacy_items = [
        {
            **item,
            "kind": "pr" if item.get("kind") in ("pr", PULL_REQUEST) else "issue",
        }
        for item in items
    ]
    return GithubRepoListing.model_validate({"items": legacy_items, "failed": listing.get("failed") or []})
