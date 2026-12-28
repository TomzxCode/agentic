"""GitHub adapter over the existing ghx/gh-backed helpers."""

from __future__ import annotations

from typing import Any

from . import refs
from .base import (
    CAP_COMMENT_PULL,
    CAP_CREATE_ISSUE,
    CAP_ISSUES,
    CAP_PULLS,
    ISSUE,
    PULL_REQUEST,
    ItemRef,
    RemoteRef,
    make_item,
)


class GitHubProvider:
    name = "github"
    capabilities = frozenset({CAP_ISSUES, CAP_PULLS, CAP_CREATE_ISSUE, CAP_COMMENT_PULL})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        remote = refs.parse_remote(remote_url)
        return remote if remote is not None and remote.provider == self.name else None

    def _normalize(self, ref: ItemRef, item: dict[str, Any]) -> dict[str, Any]:
        normalized = make_item(
            self.name,
            ref.host,
            ref.owner,
            ref.repo,
            ref.kind,
            item.get("number", ref.number),
            title=str(item.get("title") or ""),
            url=str(item.get("url") or ref.url or ""),
            state=str(item.get("state") or ""),
            is_draft=bool(item.get("is_draft")),
            merged_at=item.get("merged_at"),
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
            author=item.get("author"),
            labels=list(item.get("labels") or []),
            body=str(item.get("body") or ""),
            people=list(item.get("people") or []),
            base_branch=str(item.get("base_branch") or ""),
            head_branch=str(item.get("head_branch") or ""),
            head_sha=str(item.get("head_sha") or ""),
            review_decision=str(item.get("review_decision") or ""),
        )
        for key, value in item.items():
            if key not in normalized:
                normalized[key] = value
        return normalized

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        from .. import github as github_service

        item = github_service.fetch_github_issue(ref.owner, ref.repo, ref.number, ref.kind, host=ref.host)
        return None if item is None else self._normalize(ref, item)

    def _listing(self, ref: RemoteRef, item: dict[str, Any], kind: str) -> dict[str, Any]:
        return self._normalize(
            ItemRef(
                provider=self.name,
                host=ref.host,
                owner=ref.owner,
                repo=ref.repo,
                kind=kind,
                number=str(item.get("number") or ""),
                external_id=f"{ref.owner}/{ref.repo}#{item.get('number')}",
                url=str(item.get("url") or ""),
            ),
            item,
        )

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        from .. import github as github_service

        issues = github_service.list_github_issues(
            remote.owner, remote.repo, state=state, limit=limit, host=remote.host
        )
        return None if issues is None else [self._listing(remote, item, ISSUE) for item in issues]

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        from .. import github as github_service

        pulls = github_service.list_github_pulls(remote.owner, remote.repo, state=state, limit=limit, host=remote.host)
        return None if pulls is None else [self._listing(remote, item, PULL_REQUEST) for item in pulls]

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None:
        from .. import github as github_service

        listing = github_service.list_github_repo_items(
            remote.owner, remote.repo, state=state, limit=limit, host=remote.host
        )
        if listing is None:
            return None
        items = []
        for item in listing.get("items") or []:
            kind = PULL_REQUEST if item.get("kind") in ("pr", PULL_REQUEST) else ISSUE
            items.append(self._listing(remote, {**item, "kind": kind}, kind))
        return {"items": items, "failed": list(listing.get("failed") or [])}

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None:
        from .. import github as github_service

        issue = github_service.create_github_issue(remote.owner, remote.repo, title, body, host=remote.host)
        return None if issue is None else self._listing(remote, issue, ISSUE)

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        from .. import github as github_service

        return github_service.comment_github_pull_request(ref.owner, ref.repo, ref.number, body, host=ref.host)
