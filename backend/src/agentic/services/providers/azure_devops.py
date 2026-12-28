"""Azure DevOps Boards work items and Repos pull requests adapter."""

from __future__ import annotations

import base64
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
from .http import request_json

_CLOSED_STATES = frozenset({"closed", "done", "removed", "completed"})


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("azure_devops_token") or "").strip()
    if not token:
        return {}
    encoded = base64.b64encode(f":{token}".encode()).decode()
    return {"Authorization": f"Basic {encoded}"}


def _base(owner: str) -> str:
    org, _, project = owner.partition("/")
    if project:
        return f"https://dev.azure.com/{org}/{project}"
    return f"https://dev.azure.com/{org}"


def _state(payload: dict[str, Any]) -> str:
    value = str(payload.get("state") or payload.get("status") or "").lower()
    if value in _CLOSED_STATES:
        return "CLOSED"
    if value in ("resolved", "active", "new", "open"):
        return "OPEN"
    return str(payload.get("state") or payload.get("status") or "").upper()


def _work_item(owner: str, payload: dict[str, Any], *, include_body: bool = True) -> dict[str, Any] | None:
    fields = payload.get("fields")
    if not isinstance(fields, dict) or payload.get("id") is None:
        return None
    number = payload.get("id")
    links = payload.get("_links") or {}
    html = (links.get("html") or {}) if isinstance(links, dict) else {}
    url = str(html.get("href") or "") if isinstance(html, dict) else ""
    if not url:
        url = f"https://dev.azure.com/{owner}/_workitems/edit/{number}"
    created_by = fields.get("System.CreatedBy")
    author = None
    if isinstance(created_by, dict):
        author = str(created_by.get("displayName") or created_by.get("uniqueName") or "") or None
    assigned = fields.get("System.AssignedTo")
    people = []
    if author:
        people.append({"name": author, "handle": author, "source": "azure_devops"})
    if isinstance(assigned, dict):
        handle = str(assigned.get("displayName") or assigned.get("uniqueName") or "") or None
        if handle and not any(person["handle"] == handle for person in people):
            people.append({"name": handle, "handle": handle, "source": "azure_devops"})
    tags = str(fields.get("System.Tags") or "")
    labels = [tag.strip() for tag in tags.split(";") if tag.strip()]
    return make_item(
        "azure_devops",
        "dev.azure.com",
        owner,
        "",
        ISSUE,
        number,
        title=str(fields.get("System.Title") or ""),
        url=url,
        state=_state({"state": fields.get("System.State")}),
        created_at=fields.get("System.CreatedDate"),
        updated_at=fields.get("System.ChangedDate"),
        author=author,
        labels=labels,
        body=str(fields.get("System.Description") or "") if include_body else "",
        people=people,
    )


def _pr_state(payload: dict[str, Any]) -> str:
    status = str(payload.get("status") or "").lower()
    if status == "active":
        return "OPEN"
    if status == "completed":
        return "MERGED"
    if status == "abandoned":
        return "CLOSED"
    return status.upper()


def _pull(owner: str, repo: str, payload: dict[str, Any], *, include_body: bool = True) -> dict[str, Any]:
    number = payload.get("pullRequestId")
    raw_created_by = payload.get("createdBy")
    created_by: dict[str, Any] = raw_created_by if isinstance(raw_created_by, dict) else {}
    author = created_by.get("displayName") or created_by.get("uniqueName")
    state = _pr_state(payload)
    url = f"https://dev.azure.com/{owner}/_git/{repo}/pullrequest/{number}"
    merged_at = payload.get("closedDate") if state == "MERGED" else None
    return make_item(
        "azure_devops",
        "dev.azure.com",
        owner,
        repo,
        PULL_REQUEST,
        number,
        title=str(payload.get("title") or ""),
        url=url,
        state=state,
        is_draft=bool(payload.get("isDraft")),
        merged_at=merged_at,
        created_at=payload.get("creationDate"),
        updated_at=payload.get("closedDate") or payload.get("creationDate"),
        author=str(author) if author else None,
        labels=[],
        body=str(payload.get("description") or "") if include_body else "",
        people=[{"name": str(author), "handle": str(author), "source": "azure_devops"}] if author else [],
        base_branch=str(payload.get("targetRefName") or "").removeprefix("refs/heads/"),
        head_branch=str(payload.get("sourceRefName") or "").removeprefix("refs/heads/"),
        head_sha=str(
            (payload.get("lastMergeSourceCommit") or {}).get("commitId")
            if isinstance(payload.get("lastMergeSourceCommit"), dict)
            else ""
        ),
    )


def _pr_status_filter(state: str) -> str:
    value = str(state or "open").lower()
    if value in ("open", "opened"):
        return "active"
    if value == "merged":
        return "completed"
    if value == "closed":
        return "abandoned"
    return "all"


class AzureDevOpsProvider:
    name = "azure_devops"
    capabilities = frozenset({CAP_ISSUES, CAP_PULLS, CAP_CREATE_ISSUE, CAP_COMMENT_PULL})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        remote = refs.parse_remote(remote_url)
        return remote if remote is not None and remote.provider == self.name else None

    def _fetch_pull(self, ref: ItemRef) -> dict[str, Any] | None:
        base = _base(ref.owner)
        url = f"{base}/_apis/git/repositories/{ref.repo}/pullrequests/{ref.number}?api-version=7.1"
        payload = request_json("GET", url, headers=_headers())
        if not isinstance(payload, dict) or payload.get("pullRequestId") is None:
            return None
        return _pull(ref.owner, ref.repo, payload)

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        if ref.kind == PULL_REQUEST:
            return self._fetch_pull(ref)
        url = f"{_base(ref.owner)}/_apis/wit/workitems/{ref.number}?api-version=7.1"
        payload = request_json("GET", url, headers=_headers())
        if not isinstance(payload, dict):
            return None
        return _work_item(ref.owner, payload)

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        base = _base(remote.owner)
        wiql = request_json(
            "POST",
            f"{base}/_apis/wit/wiql?api-version=7.1",
            headers=_headers(),
            json={"query": "SELECT [System.Id] FROM WorkItems ORDER BY [System.ChangedDate] DESC"},
        )
        if not isinstance(wiql, dict) or not isinstance(wiql.get("workItems"), list):
            return None
        ids = [
            int(entry["id"])
            for entry in wiql["workItems"]
            if isinstance(entry, dict) and isinstance(entry.get("id"), int)
        ][: max(1, limit)]
        if not ids:
            return []
        payload = request_json(
            "POST",
            f"{base}/_apis/wit/workitemsbatch?api-version=7.1",
            headers=_headers(),
            json={"ids": ids[:200]},
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
            return None
        items = [
            item
            for entry in payload["value"]
            if isinstance(entry, dict) and (item := _work_item(remote.owner, entry)) is not None
        ]
        wanted = str(state or "open").lower()
        if wanted == "open":
            items = [item for item in items if item["state"] == "OPEN"]
        elif wanted == "closed":
            items = [item for item in items if item["state"] == "CLOSED"]
        return items[: max(1, limit)]

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        base = _base(remote.owner)
        rows: list[dict[str, Any]] = []
        skip = 0
        page_size = max(1, min(limit, 100))
        while len(rows) < limit:
            url = f"{base}/_apis/git/repositories/{remote.repo}/pullrequests"
            payload = request_json(
                "GET",
                url,
                headers=_headers(),
                params={
                    "api-version": "7.1",
                    "searchCriteria.status": _pr_status_filter(state),
                    "$top": page_size,
                    "$skip": skip,
                },
            )
            if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
                return None
            page = [entry for entry in payload["value"] if isinstance(entry, dict)]
            rows.extend(page)
            if len(page) < page_size:
                break
            skip += page_size
        wanted = str(state or "open").lower()
        items = [_pull(remote.owner, remote.repo, entry) for entry in rows[:limit]]
        if wanted == "open":
            items = [item for item in items if item["state"] == "OPEN"]
        elif wanted == "closed":
            items = [item for item in items if item["state"] == "CLOSED"]
        elif wanted == "merged":
            items = [item for item in items if item["state"] == "MERGED"]
        return items[:limit]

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
        base = _base(remote.owner)
        headers = {**_headers(), "Content-Type": "application/json-patch+json"}
        payload = request_json(
            "POST",
            f"{base}/_apis/wit/workitems/$Issue?api-version=7.1",
            headers=headers,
            json=[
                {"op": "add", "path": "/fields/System.Title", "value": title},
                {"op": "add", "path": "/fields/System.Description", "value": body},
            ],
        )
        if not isinstance(payload, dict):
            return None
        return _work_item(remote.owner, payload)

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        base = _base(ref.owner)
        url = f"{base}/_apis/git/repositories/{ref.repo}/pullrequests/{ref.number}/threads?api-version=7.1"
        payload = request_json(
            "POST",
            url,
            headers=_headers(),
            json={
                "comments": [{"parentCommentId": 0, "content": body, "commentType": 1}],
                "status": 1,
            },
        )
        return None if isinstance(payload, dict) else "Azure DevOps did not accept the comment"
