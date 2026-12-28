"""GitLab adapter over the REST API v4."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ... import settings_store
from ...parallel import run_parallel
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
from .http import request_json, request_list

_STATES = {"opened": "OPEN", "closed": "CLOSED", "merged": "MERGED", "locked": "OPEN"}


def _state_param(state: str, *, allow_merged: bool) -> str:
    value = str(state or "open").lower()
    if value == "open":
        return "opened"
    if value == "merged":
        return "merged" if allow_merged else "all"
    if value in ("opened", "closed", "all"):
        return value
    return "all"


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("gitlab_token") or "").strip()
    return {"PRIVATE-TOKEN": token} if token else {}


def _base(host: str) -> str:
    return f"https://{host or 'gitlab.com'}/api/v4"


def _project(owner: str, repo: str) -> str:
    return quote(f"{owner}/{repo}", safe="")


def _author(payload: dict[str, Any]) -> str | None:
    author = payload.get("author")
    if isinstance(author, dict):
        return str(author.get("username") or author.get("name") or "") or None
    return str(author) if author else None


def _labels(payload: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    for label in payload.get("labels") or []:
        name = label.get("name") if isinstance(label, dict) else label
        if name:
            labels.append(str(name))
    return labels


def _people(payload: dict[str, Any]) -> list[dict[str, Any]]:
    people: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(entry: object) -> None:
        if not isinstance(entry, dict):
            return
        handle = str(entry.get("username") or entry.get("name") or "").strip()
        if not handle or handle.lower() in seen:
            return
        seen.add(handle.lower())
        people.append({"name": handle, "handle": handle, "source": "gitlab"})

    add(payload.get("author"))
    for entry in payload.get("assignees") or []:
        add(entry)
    return people


def _field(payload: dict[str, Any], key: str, fallback: Any = None) -> Any:
    value = payload.get(key)
    return fallback if value is None else value


def _item(
    host: str,
    owner: str,
    repo: str,
    kind: str,
    payload: dict[str, Any],
    *,
    include_body: bool = True,
) -> dict[str, Any]:
    number = _field(payload, "iid", payload.get("number"))
    state = _STATES.get(str(payload.get("state") or "").lower(), str(payload.get("state") or "").upper())
    is_draft = bool(payload.get("draft") or payload.get("work_in_progress"))
    url = str(payload.get("web_url") or payload.get("url") or "")
    if not url and number is not None:
        path = "merge_requests" if kind == PULL_REQUEST else "issues"
        url = f"https://{host}/{owner}/{repo}/-/{path}/{number}"
    return make_item(
        "gitlab",
        host,
        owner,
        repo,
        kind,
        number,
        title=str(payload.get("title") or ""),
        url=url,
        state=state,
        is_draft=is_draft,
        merged_at=payload.get("merged_at"),
        created_at=payload.get("created_at"),
        updated_at=payload.get("updated_at"),
        author=_author(payload),
        labels=_labels(payload),
        body=str(payload.get("description") or "") if include_body else "",
        people=_people(payload),
        base_branch=str(payload.get("target_branch") or ""),
        head_branch=str(payload.get("source_branch") or ""),
        head_sha=str(payload.get("sha") or ""),
    )


class GitLabProvider:
    name = "gitlab"
    capabilities = frozenset({CAP_ISSUES, CAP_PULLS, CAP_CREATE_ISSUE, CAP_COMMENT_PULL})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        remote = refs.parse_remote(remote_url)
        return remote if remote is not None and remote.provider == self.name else None

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        endpoint = "merge_requests" if ref.kind == PULL_REQUEST else "issues"
        url = f"{_base(ref.host)}/projects/{_project(ref.owner, ref.repo)}/{endpoint}/{ref.number}"
        payload = request_json("GET", url, headers=_headers())
        if not isinstance(payload, dict):
            return None
        return _item(ref.host, ref.owner, ref.repo, ref.kind, payload)

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        url = f"{_base(remote.host)}/projects/{_project(remote.owner, remote.repo)}/issues"
        payload = request_list(
            url,
            headers=_headers(),
            params={"state": _state_param(state, allow_merged=False)},
            limit=max(1, limit),
            page_size=100,
        )
        if not isinstance(payload, list):
            return None
        return [
            _item(remote.host, remote.owner, remote.repo, ISSUE, entry) for entry in payload if isinstance(entry, dict)
        ]

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        url = f"{_base(remote.host)}/projects/{_project(remote.owner, remote.repo)}/merge_requests"
        payload = request_list(
            url,
            headers=_headers(),
            params={"state": _state_param(state, allow_merged=True)},
            limit=max(1, limit),
            page_size=100,
        )
        if not isinstance(payload, list):
            return None
        return [
            _item(remote.host, remote.owner, remote.repo, PULL_REQUEST, entry)
            for entry in payload
            if isinstance(entry, dict)
        ]

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None:
        issues, pulls = run_parallel(
            [
                lambda: self.list_issues(remote, state=state, limit=limit),
                lambda: self.list_pulls(remote, state=state, limit=limit),
            ]
        )
        if issues is None and pulls is None:
            return None
        failed = []
        if issues is None:
            failed.append("issues")
        if pulls is None:
            failed.append("pull requests")
        items = []
        for item in issues or []:
            items.append({**item, "body": ""})
        for item in pulls or []:
            items.append({**item, "body": ""})
        return {"items": items, "failed": failed}

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None:
        url = f"{_base(remote.host)}/projects/{_project(remote.owner, remote.repo)}/issues"
        payload = request_json("POST", url, headers=_headers(), json={"title": title, "description": body})
        if not isinstance(payload, dict):
            return None
        return _item(remote.host, remote.owner, remote.repo, ISSUE, payload)

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        url = f"{_base(ref.host)}/projects/{_project(ref.owner, ref.repo)}/merge_requests/{ref.number}/notes"
        payload = request_json("POST", url, headers=_headers(), json={"body": body})
        return None if isinstance(payload, dict) else "GitLab did not accept the comment"
