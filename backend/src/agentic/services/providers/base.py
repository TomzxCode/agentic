"""Shared types and the adapter contract for issue and pull request providers.

An adapter turns one provider's URL, remote, and API objects into a common
representation so the rest of the app reads an issue or pull request without
asking which host it came from. Providers expose capabilities (issues, pull
requests, issue creation, pull request comments) because trackers such as
Linear do not host repositories or pull requests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

ISSUE = "issue"
PULL_REQUEST = "pull_request"

CAP_ISSUES = "issues"
CAP_PULLS = "pull_requests"
CAP_CREATE_ISSUE = "create_issue"
CAP_COMMENT_PULL = "comment_pull"


class ProviderError(RuntimeError):
    """A provider operation could not run or returned an error."""


class ProviderUnsupported(ProviderError):
    """The provider does not support the requested operation."""


@dataclass(frozen=True)
class ItemRef:
    """A provider-neutral reference to one issue or pull request."""

    provider: str
    host: str
    owner: str
    repo: str
    kind: str
    number: str
    external_id: str
    url: str = ""

    @property
    def repository(self) -> str:
        return f"{self.owner}/{self.repo}" if self.repo else self.owner


@dataclass(frozen=True)
class RemoteRef:
    """A provider-neutral repository reference parsed from a git remote."""

    provider: str
    host: str
    owner: str
    repo: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


def make_item(
    provider: str,
    host: str,
    owner: str,
    repo: str,
    kind: str,
    number: Any,
    *,
    title: str = "",
    url: str = "",
    state: str = "",
    is_draft: bool = False,
    merged_at: str | None = None,
    created_at: str | None = None,
    updated_at: str | None = None,
    author: str | None = None,
    labels: list[str] | None = None,
    body: str = "",
    people: list[dict[str, Any]] | None = None,
    base_branch: str = "",
    head_branch: str = "",
    head_sha: str = "",
    review_decision: str = "",
) -> dict[str, Any]:
    """One normalized issue or pull request payload."""
    return {
        "provider": provider,
        "host": host,
        "owner": owner,
        "repo": repo,
        "kind": kind,
        "number": number,
        "title": title,
        "url": url,
        "state": state,
        "is_draft": is_draft,
        "merged_at": merged_at,
        "created_at": created_at,
        "updated_at": updated_at,
        "author": author,
        "labels": labels or [],
        "body": body,
        "people": people or [],
        "base_branch": base_branch,
        "head_branch": head_branch,
        "head_sha": head_sha,
        "review_decision": review_decision,
    }


@runtime_checkable
class Provider(Protocol):
    """One issue/PR provider and the operations it supports."""

    name: str
    capabilities: frozenset[str]

    def parse_item_url(self, url: str) -> ItemRef | None: ...

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None: ...

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None: ...

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None: ...

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None: ...

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None: ...

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None: ...

    def comment_pull(self, ref: ItemRef, body: str) -> str | None: ...
