"""Bitbucket Cloud and Bitbucket Data Center adapter."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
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
    ProviderUnsupported,
    RemoteRef,
    make_item,
)
from .http import request_json

_CLOUD_BASE = "https://api.bitbucket.org/2.0"
_CLOUD_HOST = "bitbucket.org"
_CLOUD_ISSUE_CLOSED = frozenset({"resolved", "closed", "wontfix", "invalid", "duplicate"})
_CLOUD_PR_STATES = {"OPEN": "OPEN", "MERGED": "MERGED", "DECLINED": "CLOSED", "SUPERSEDED": "CLOSED"}


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("bitbucket_token") or "").strip()
    if not token:
        return {}
    username = (settings_store.runtime_setting("bitbucket_username") or "").strip()
    if username or ":" in token:
        raw = f"{username}:{token}" if username else token
        return {"Authorization": f"Basic {base64.b64encode(raw.encode()).decode()}"}
    return {"Authorization": f"Bearer {token}"}


def _is_cloud(host: str) -> bool:
    return host == _CLOUD_HOST


def _cloud_headers() -> dict[str, str]:
    return _headers()


def _cloud_repo(owner: str, repo: str) -> str:
    return f"{quote(owner, safe='')}/{quote(repo, safe='')}"


def _cloud_url(host: str, owner: str, repo: str, kind: str, number: object) -> str:
    path = "pull-requests" if kind == PULL_REQUEST else "issues"
    return f"https://{host}/{owner}/{repo}/{path}/{number}"


def _cloud_author(payload: dict[str, Any]) -> str | None:
    author = payload.get("author") or payload.get("reporter") or {}
    if isinstance(author, dict):
        return str(author.get("display_name") or author.get("nickname") or author.get("username") or "") or None
    return str(author) if author else None


def _cloud_state(payload: dict[str, Any], kind: str) -> str:
    value = str(payload.get("state") or "").lower()
    if kind == PULL_REQUEST:
        return _CLOUD_PR_STATES.get(value.upper(), value.upper())
    if value in _CLOUD_ISSUE_CLOSED:
        return "CLOSED"
    return "OPEN" if value else ""


def _cloud_item(
    ref: ItemRef,
    payload: dict[str, Any],
    *,
    kind: str | None = None,
    include_body: bool = True,
) -> dict[str, Any]:
    item_kind = kind or ref.kind
    number = payload.get("id", ref.number)
    links = payload.get("links") or {}
    html = (links.get("html") or {}) if isinstance(links, dict) else {}
    url = str(html.get("href") or "") if isinstance(html, dict) else ""
    if not url:
        url = _cloud_url(ref.host, ref.owner, ref.repo, item_kind, number)
    content = payload.get("content")
    issue_body = content.get("raw") if isinstance(content, dict) else None
    body = payload.get("description") if item_kind == PULL_REQUEST else issue_body
    author = _cloud_author(payload)
    people = []
    if author:
        people.append({"name": author, "handle": author, "source": "bitbucket"})
    if item_kind == PULL_REQUEST:
        for reviewer in (payload.get("reviewers") or []) if isinstance(payload.get("reviewers"), list) else []:
            if isinstance(reviewer, dict):
                login = reviewer.get("display_name") or reviewer.get("nickname") or reviewer.get("username")
                if login and not any(person["handle"] == str(login) for person in people):
                    people.append({"name": str(login), "handle": str(login), "source": "bitbucket"})
    raw_source = payload.get("source")
    source: dict[str, Any] = raw_source if isinstance(raw_source, dict) else {}
    raw_destination = payload.get("destination")
    destination: dict[str, Any] = raw_destination if isinstance(raw_destination, dict) else {}
    raw_commit = source.get("commit")
    commit: dict[str, Any] = raw_commit if isinstance(raw_commit, dict) else {}
    raw_source_branch = source.get("branch")
    source_branch: dict[str, Any] = raw_source_branch if isinstance(raw_source_branch, dict) else {}
    raw_destination_branch = destination.get("branch")
    destination_branch: dict[str, Any] = raw_destination_branch if isinstance(raw_destination_branch, dict) else {}
    return make_item(
        "bitbucket",
        ref.host,
        ref.owner,
        ref.repo,
        item_kind,
        number,
        title=str(payload.get("title") or ""),
        url=url,
        state=_cloud_state(payload, item_kind),
        is_draft=bool(payload.get("draft")),
        merged_at=payload.get("merged_on"),
        created_at=payload.get("created_on"),
        updated_at=payload.get("updated_on"),
        author=author,
        labels=[],
        body=str(body or "") if include_body else "",
        people=people,
        base_branch=str(destination_branch.get("name") or ""),
        head_branch=str(source_branch.get("name") or ""),
        head_sha=str(commit.get("hash") or ""),
    )


def _cloud_values(path: str, params: dict[str, Any], limit: int) -> list[dict[str, Any]] | None:
    rows: list[dict[str, Any]] = []
    url: str | None = f"{_CLOUD_BASE}{path}"
    query: dict[str, Any] | None = {**params, "pagelen": max(1, min(limit, 100))}
    while url and len(rows) < limit:
        payload = request_json("GET", url, headers=_cloud_headers(), params=query)
        if not isinstance(payload, dict):
            return None
        values = payload.get("values")
        if not isinstance(values, list):
            return None
        rows.extend(entry for entry in values if isinstance(entry, dict))
        url = str(payload.get("next") or "") or None
        query = None
    return rows[:limit]


def _epoch_ms(value: object) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(str(value)) / 1000, tz=UTC).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _datacenter_state(payload: dict[str, Any]) -> str:
    value = str(payload.get("state") or "").upper()
    if value == "DECLINED":
        return "CLOSED"
    return value


def _datacenter_item(ref: ItemRef, payload: dict[str, Any], *, include_body: bool = True) -> dict[str, Any]:
    raw_author = payload.get("author")
    author: dict[str, Any] = raw_author if isinstance(raw_author, dict) else {}
    raw_user = author.get("user")
    user: dict[str, Any] = raw_user if isinstance(raw_user, dict) else {}
    author_name = user.get("displayName") or user.get("name") or user.get("emailAddress") or author.get("displayName")
    raw_from_ref = payload.get("fromRef")
    from_ref: dict[str, Any] = raw_from_ref if isinstance(raw_from_ref, dict) else {}
    raw_to_ref = payload.get("toRef")
    to_ref: dict[str, Any] = raw_to_ref if isinstance(raw_to_ref, dict) else {}
    state = _datacenter_state(payload)
    number = payload.get("id", ref.number)
    url = f"https://{ref.host}/projects/{ref.owner}/repos/{ref.repo}/pull-requests/{number}"
    links = payload.get("links") or {}
    if isinstance(links, dict):
        self_links = links.get("self")
        if isinstance(self_links, list) and self_links and isinstance(self_links[0], dict):
            html = self_links[0].get("href")
            if html:
                url = (
                    str(html).split("/rest/api/")[0] + f"/projects/{ref.owner}/repos/{ref.repo}/pull-requests/{number}"
                )
    people = []
    if author_name:
        people.append({"name": str(author_name), "handle": str(author_name), "source": "bitbucket"})
    return make_item(
        "bitbucket",
        ref.host,
        ref.owner,
        ref.repo,
        PULL_REQUEST,
        number,
        title=str(payload.get("title") or ""),
        url=url,
        state=state,
        is_draft=bool(payload.get("draft")),
        merged_at=_epoch_ms(payload.get("mergedDate") or payload.get("updatedDate")) if state == "MERGED" else None,
        created_at=_epoch_ms(payload.get("createdDate")),
        updated_at=_epoch_ms(payload.get("updatedDate")),
        author=str(author_name) if author_name else None,
        labels=[],
        body=str(payload.get("description") or "") if include_body else "",
        people=people,
        base_branch=str(to_ref.get("displayId") or ""),
        head_branch=str(from_ref.get("displayId") or ""),
        head_sha=str(from_ref.get("latestCommit") or ""),
    )


class BitbucketProvider:
    name = "bitbucket"
    capabilities = frozenset({CAP_ISSUES, CAP_PULLS, CAP_CREATE_ISSUE, CAP_COMMENT_PULL})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        remote = refs.parse_remote(remote_url)
        return remote if remote is not None and remote.provider == self.name else None

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        if _is_cloud(ref.host):
            path = "pullrequests" if ref.kind == PULL_REQUEST else "issues"
            url = f"{_CLOUD_BASE}/repositories/{_cloud_repo(ref.owner, ref.repo)}/{path}/{ref.number}"
            payload = request_json("GET", url, headers=_cloud_headers())
            if not isinstance(payload, dict):
                return None
            return _cloud_item(ref, payload)
        if ref.kind == ISSUE:
            raise ProviderUnsupported("Bitbucket Data Center has no issue tracker")
        url = (
            f"https://{ref.host}/rest/api/1.0/projects/{quote(ref.owner, safe='')}"
            f"/repos/{quote(ref.repo, safe='')}/pull-requests/{ref.number}"
        )
        payload = request_json("GET", url, headers=_headers())
        if not isinstance(payload, dict):
            return None
        return _datacenter_item(ref, payload)

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        if not _is_cloud(remote.host):
            raise ProviderUnsupported("Bitbucket Data Center has no issue tracker")
        payload = _cloud_values(
            f"/repositories/{_cloud_repo(remote.owner, remote.repo)}/issues",
            {},
            max(1, limit),
        )
        if payload is None:
            return None
        ref = ItemRef("bitbucket", remote.host, remote.owner, remote.repo, ISSUE, "", "", "")
        items = [_cloud_item(ref, entry, kind=ISSUE) for entry in payload]
        wanted = str(state or "open").lower()
        if wanted == "open":
            items = [item for item in items if item["state"] == "OPEN"]
        elif wanted == "closed":
            items = [item for item in items if item["state"] == "CLOSED"]
        return items[: max(1, limit)]

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        if _is_cloud(remote.host):
            values = _cloud_values(
                f"/repositories/{_cloud_repo(remote.owner, remote.repo)}/pullrequests",
                {},
                max(1, limit),
            )
            if values is None:
                return None
            ref = ItemRef("bitbucket", remote.host, remote.owner, remote.repo, PULL_REQUEST, "", "", "")
            items = [_cloud_item(ref, entry, kind=PULL_REQUEST) for entry in values]
        else:
            state_value = {
                "open": "OPEN",
                "merged": "MERGED",
                "closed": "DECLINED",
                "merged_or_closed": "MERGED",
            }.get(str(state or "open").lower())
            rows: list[dict[str, Any]] = []
            start = 0
            page_size = max(1, min(limit, 100))
            while len(rows) < limit:
                params: dict[str, Any] = {"limit": page_size}
                if start:
                    params["start"] = start
                if state_value:
                    params["state"] = state_value
                url = (
                    f"https://{remote.host}/rest/api/1.0/projects/{quote(remote.owner, safe='')}"
                    f"/repos/{quote(remote.repo, safe='')}/pull-requests"
                )
                payload = request_json("GET", url, headers=_headers(), params=params)
                if not isinstance(payload, dict) or not isinstance(payload.get("values"), list):
                    return None
                rows.extend(entry for entry in payload["values"] if isinstance(entry, dict))
                if payload.get("isLastPage") or not payload.get("nextPageStart"):
                    break
                start = int(payload["nextPageStart"])
            ref = ItemRef("bitbucket", remote.host, remote.owner, remote.repo, PULL_REQUEST, "", "", "")
            items = [_datacenter_item(ref, entry) for entry in rows[:limit]]
        wanted = str(state or "open").lower()
        if wanted == "open":
            items = [item for item in items if item["state"] == "OPEN"]
        elif wanted == "closed":
            items = [item for item in items if item["state"] == "CLOSED"]
        elif wanted == "merged":
            items = [item for item in items if item["state"] == "MERGED"]
        return items[: max(1, limit)]

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None:
        if _is_cloud(remote.host):
            issues, pulls = run_parallel(
                [
                    lambda: self.list_issues(remote, state=state, limit=limit),
                    lambda: self.list_pulls(remote, state=state, limit=limit),
                ]
            )
        else:
            issues = []
            pulls = self.list_pulls(remote, state=state, limit=limit)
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
        if not _is_cloud(remote.host):
            raise ProviderUnsupported("Bitbucket Data Center has no issue tracker")
        url = f"{_CLOUD_BASE}/repositories/{_cloud_repo(remote.owner, remote.repo)}/issues"
        payload = request_json(
            "POST",
            url,
            headers=_cloud_headers(),
            json={"title": title, "content": {"raw": body}},
        )
        if not isinstance(payload, dict):
            return None
        ref = ItemRef("bitbucket", remote.host, remote.owner, remote.repo, ISSUE, "", "", "")
        return _cloud_item(ref, payload)

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        if _is_cloud(ref.host):
            url = f"{_CLOUD_BASE}/repositories/{_cloud_repo(ref.owner, ref.repo)}/pullrequests/{ref.number}/comments"
            payload = request_json("POST", url, headers=_cloud_headers(), json={"content": {"raw": body}})
        else:
            url = (
                f"https://{ref.host}/rest/api/1.0/projects/{quote(ref.owner, safe='')}"
                f"/repos/{quote(ref.repo, safe='')}/pull-requests/{ref.number}/comments"
            )
            payload = request_json("POST", url, headers=_headers(), json={"text": body})
        return None if isinstance(payload, dict) else "Bitbucket did not accept the comment"
