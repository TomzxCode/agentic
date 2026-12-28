"""Gitea and Forgejo adapter over the REST API v1."""

from __future__ import annotations

from typing import Any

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


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("gitea_token") or "").strip()
    return {"Authorization": f"token {token}"} if token else {}


def _base(host: str) -> str:
    return f"https://{host or 'gitea.com'}/api/v1"


def _author(payload: dict[str, Any]) -> str | None:
    user = payload.get("user")
    if isinstance(user, dict):
        return str(user.get("login") or user.get("full_name") or "") or None
    return str(user) if user else None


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
        handle = str(entry.get("login") or entry.get("full_name") or "").strip()
        if not handle or handle.lower() in seen:
            return
        seen.add(handle.lower())
        people.append({"name": handle, "handle": handle, "source": "gitea"})

    add(payload.get("user"))
    for entry in payload.get("assignees") or []:
        add(entry)
    return people


def _state(payload: dict[str, Any], kind: str) -> str:
    if kind == PULL_REQUEST and (payload.get("merged") or payload.get("merged_at")):
        return "MERGED"
    value = str(payload.get("state") or "").lower()
    if value == "open":
        return "OPEN"
    if value == "closed":
        return "CLOSED"
    return value.upper()


def _item(
    host: str,
    owner: str,
    repo: str,
    kind: str,
    payload: dict[str, Any],
    *,
    include_body: bool = True,
) -> dict[str, Any]:
    number = payload.get("number")
    state = _state(payload, kind)
    url = str(payload.get("html_url") or payload.get("url") or "")
    if not url and number is not None:
        path = "pulls" if kind == PULL_REQUEST else "issues"
        url = f"https://{host}/{owner}/{repo}/{path}/{number}"
    raw_head = payload.get("head")
    head: dict[str, Any] = raw_head if isinstance(raw_head, dict) else {}
    raw_base = payload.get("base")
    base: dict[str, Any] = raw_base if isinstance(raw_base, dict) else {}
    return make_item(
        "gitea",
        host,
        owner,
        repo,
        kind,
        number,
        title=str(payload.get("title") or ""),
        url=url,
        state=state,
        is_draft=bool(payload.get("draft")),
        merged_at=payload.get("merged_at"),
        created_at=payload.get("created_at"),
        updated_at=payload.get("updated_at"),
        author=_author(payload),
        labels=_labels(payload),
        body=str(payload.get("body") or "") if include_body else "",
        people=_people(payload),
        base_branch=str(base.get("ref") or ""),
        head_branch=str(head.get("ref") or ""),
        head_sha=str(head.get("sha") or ""),
    )


def _state_param(state: str) -> str:
    value = str(state or "open").lower()
    if value in ("open", "closed", "all"):
        return value
    if value == "merged":
        return "closed"
    return "all"


class GiteaProvider:
    name = "gitea"
    capabilities = frozenset({CAP_ISSUES, CAP_PULLS, CAP_CREATE_ISSUE, CAP_COMMENT_PULL})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        remote = refs.parse_remote(remote_url)
        return remote if remote is not None and remote.provider == self.name else None

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        endpoint = "pulls" if ref.kind == PULL_REQUEST else "issues"
        url = f"{_base(ref.host)}/repos/{ref.owner}/{ref.repo}/{endpoint}/{ref.number}"
        payload = request_json("GET", url, headers=_headers())
        if not isinstance(payload, dict):
            return None
        return _item(ref.host, ref.owner, ref.repo, ref.kind, payload)

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        url = f"{_base(remote.host)}/repos/{remote.owner}/{remote.repo}/issues"
        payload = request_list(
            url,
            headers=_headers(),
            params={"state": _state_param(state), "type": "issues"},
            limit=max(1, limit),
            page_size=50,
            size_param="limit",
        )
        if not isinstance(payload, list):
            return None
        return [
            _item(remote.host, remote.owner, remote.repo, ISSUE, entry) for entry in payload if isinstance(entry, dict)
        ]

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        url = f"{_base(remote.host)}/repos/{remote.owner}/{remote.repo}/pulls"
        payload = request_list(
            url,
            headers=_headers(),
            params={"state": _state_param(state)},
            limit=max(1, limit),
            page_size=50,
            size_param="limit",
        )
        if not isinstance(payload, list):
            return None
        pulls = [
            _item(remote.host, remote.owner, remote.repo, PULL_REQUEST, entry)
            for entry in payload
            if isinstance(entry, dict)
        ]
        if str(state or "").lower() == "merged":
            pulls = [pull for pull in pulls if pull["state"] == "MERGED"]
        return pulls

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
        items = [{**item, "body": ""} for item in issues or []]
        items += [{**item, "body": ""} for item in pulls or []]
        return {"items": items, "failed": failed}

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None:
        url = f"{_base(remote.host)}/repos/{remote.owner}/{remote.repo}/issues"
        payload = request_json("POST", url, headers=_headers(), json={"title": title, "body": body})
        if not isinstance(payload, dict):
            return None
        return _item(remote.host, remote.owner, remote.repo, ISSUE, payload)

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        url = f"{_base(ref.host)}/repos/{ref.owner}/{ref.repo}/issues/{ref.number}/comments"
        payload = request_json("POST", url, headers=_headers(), json={"body": body})
        return None if isinstance(payload, dict) else "Gitea did not accept the comment"
