"""Jira Cloud and Data Center adapter for issue reads."""

from __future__ import annotations

import base64
from typing import Any

from ... import settings_store
from . import refs
from .base import (
    CAP_ISSUES,
    ISSUE,
    ItemRef,
    ProviderUnsupported,
    RemoteRef,
    make_item,
)
from .http import request_json

_FIELDS = "summary,description,status,created,updated,reporter,assignee,labels,issuetype,project"


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("jira_token") or "").strip()
    if not token:
        return {}
    email = (settings_store.runtime_setting("jira_email") or "").strip()
    if email:
        encoded = base64.b64encode(f"{email}:{token}".encode()).decode()
        return {"Authorization": f"Basic {encoded}"}
    if ":" in token:
        encoded = base64.b64encode(token.encode()).decode()
        return {"Authorization": f"Basic {encoded}"}
    return {"Authorization": f"Bearer {token}"}


def _adf_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(filter(None, (_adf_text(entry) for entry in value)))
    if isinstance(value, dict):
        text = value.get("text")
        if isinstance(text, str):
            return text
        return _adf_text(value.get("content") or [])
    return ""


def _person(entry: object) -> str | None:
    if not isinstance(entry, dict):
        return None
    return str(entry.get("displayName") or entry.get("name") or entry.get("emailAddress") or "") or None


def _item(ref: ItemRef, payload: dict[str, Any]) -> dict[str, Any] | None:
    fields = payload.get("fields")
    if not isinstance(fields, dict):
        return None
    key = str(payload.get("key") or ref.number)
    raw_status = fields.get("status")
    status: dict[str, Any] = raw_status if isinstance(raw_status, dict) else {}
    raw_category = status.get("statusCategory")
    category: dict[str, Any] = raw_category if isinstance(raw_category, dict) else {}
    status_name = str(status.get("name") or "").lower()
    state = (
        "CLOSED"
        if str(category.get("key") or "").lower() == "done"
        or status_name
        in (
            "done",
            "closed",
            "resolved",
        )
        else "OPEN"
    )
    author = _person(fields.get("reporter"))
    assignee = _person(fields.get("assignee"))
    people = []
    for name in (author, assignee):
        if name and not any(person["handle"] == name for person in people):
            people.append({"name": name, "handle": name, "source": "jira"})
    description = fields.get("description")
    body = (
        _adf_text(description)
        if not isinstance(description, str) and description is not None
        else str(description or "")
    )
    labels = [str(label) for label in (fields.get("labels") or []) if label]
    return make_item(
        "jira",
        ref.host,
        ref.owner,
        "",
        ISSUE,
        key,
        title=str(fields.get("summary") or ""),
        url=f"https://{ref.host}/browse/{key}",
        state=state,
        created_at=fields.get("created"),
        updated_at=fields.get("updated"),
        author=author,
        labels=labels,
        body=body,
        people=people,
    )


class JiraProvider:
    name = "jira"
    capabilities = frozenset({CAP_ISSUES})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        return None

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        url = f"https://{ref.host}/rest/api/2/issue/{ref.number}"
        payload = request_json("GET", url, headers=_headers(), params={"fields": _FIELDS})
        if not isinstance(payload, dict):
            return None
        return _item(ref, payload)

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        raise ProviderUnsupported("Jira issues are read by URL; list them through Jira's project UI")

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        raise ProviderUnsupported("Jira has no pull requests")

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None:
        raise ProviderUnsupported("Jira has no repositories")

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None:
        raise ProviderUnsupported("Jira issue creation needs a project key")

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        raise ProviderUnsupported("Jira has no pull requests")
