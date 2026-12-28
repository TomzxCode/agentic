"""Request and response models for the issue/PR provider endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class ProviderInfo(BaseModel):
    """One issue/PR provider and the operations it supports."""

    name: str
    capabilities: list[str] = []
    hosts: list[str] = []


class ProviderItemRead(BaseModel):
    """One issue or pull request normalized across providers."""

    provider: str
    host: str = ""
    owner: str = ""
    repo: str = ""
    kind: str = "issue"
    number: int | str
    title: str = ""
    url: str = ""
    state: str = ""
    is_draft: bool = False
    merged_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    author: str | None = None
    labels: list[str] = []
    body: str = ""
    base_branch: str = ""
    head_branch: str = ""
    head_sha: str = ""
    review_decision: str = ""


class ProviderRepoListing(BaseModel):
    """A repository's issues and pull requests, plus each kind that could not be listed."""

    items: list[ProviderItemRead] = []
    failed: list[str] = []


class ProviderIssueCreate(BaseModel):
    """The title and body for a new issue, in a registered repository or explicit coordinates."""

    repository_id: str | None = None
    provider: str | None = None
    host: str | None = None
    owner: str | None = None
    repo: str | None = None
    title: str
    body: str = ""


class ProviderCommentRequest(BaseModel):
    """The pull request URL and top-level comment body."""

    url: str
    body: str


class ProviderComment(BaseModel):
    """The pull request the app just commented on."""

    url: str
    commented: bool = True
