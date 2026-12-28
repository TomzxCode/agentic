"""Linear adapter for issues read through the GraphQL API."""

from __future__ import annotations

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

API_URL = "https://api.linear.app/graphql"

_ISSUE_QUERY = """
query Issue($id: String!) {
  issue(id: $id) {
    id
    identifier
    title
    description
    url
    createdAt
    updatedAt
    state { name type }
    author { name displayName }
    assignee { name displayName }
    labels { nodes { name } }
  }
}
"""


def _headers() -> dict[str, str]:
    token = (settings_store.runtime_setting("linear_token") or "").strip()
    if not token:
        return {}
    return {"Authorization": token}


def _graphql(query: str, variables: dict[str, Any]) -> dict[str, Any] | None:
    payload = request_json("POST", API_URL, headers=_headers(), json={"query": query, "variables": variables})
    if not isinstance(payload, dict) or payload.get("errors"):
        return None
    data = payload.get("data")
    return data if isinstance(data, dict) else None


def _person_name(entry: object) -> str | None:
    if not isinstance(entry, dict):
        return None
    return str(entry.get("displayName") or entry.get("name") or "") or None


def _state(payload: dict[str, Any]) -> str:
    state = payload.get("state")
    state_type = state.get("type") if isinstance(state, dict) else ""
    if str(state_type or "").lower() in ("completed", "canceled", "cancelled"):
        return "CLOSED"
    return "OPEN"


class LinearProvider:
    name = "linear"
    capabilities = frozenset({CAP_ISSUES})

    def parse_item_url(self, url: str) -> ItemRef | None:
        ref = refs.parse_item_url(url)
        return ref if ref is not None and ref.provider == self.name else None

    def parse_remote(self, remote_url: str | None) -> RemoteRef | None:
        return None

    def fetch_item(self, ref: ItemRef) -> dict[str, Any] | None:
        data = _graphql(_ISSUE_QUERY, {"id": ref.number})
        if data is None or not isinstance(data.get("issue"), dict):
            return None
        issue = data["issue"]
        labels_node = issue.get("labels") or {}
        labels = [
            str(node.get("name"))
            for node in (labels_node.get("nodes") if isinstance(labels_node, dict) else []) or []
            if isinstance(node, dict) and node.get("name")
        ]
        author = _person_name(issue.get("author"))
        assignee = _person_name(issue.get("assignee"))
        people: list[dict[str, Any]] = []
        for name in (author, assignee):
            if name and not any(person.get("handle") == name for person in people):
                people.append({"name": name, "handle": name, "source": "linear"})
        return make_item(
            self.name,
            "linear.app",
            ref.owner,
            "",
            ISSUE,
            str(issue.get("identifier") or ref.number),
            title=str(issue.get("title") or ""),
            url=str(issue.get("url") or ref.url or ""),
            state=_state(issue),
            created_at=issue.get("createdAt"),
            updated_at=issue.get("updatedAt"),
            author=author,
            labels=labels,
            body=str(issue.get("description") or ""),
            people=people,
        )

    def list_issues(self, remote: RemoteRef, state: str = "open", limit: int = 20) -> list[dict[str, Any]] | None:
        raise ProviderUnsupported("Linear issues are read by URL; list them through a Linear workspace")

    def list_pulls(self, remote: RemoteRef, state: str = "open", limit: int = 100) -> list[dict[str, Any]] | None:
        raise ProviderUnsupported("Linear has no pull requests")

    def list_repo_items(self, remote: RemoteRef, state: str = "all", limit: int = 1000) -> dict[str, Any] | None:
        raise ProviderUnsupported("Linear has no repositories")

    def create_issue(self, remote: RemoteRef, title: str, body: str = "") -> dict[str, Any] | None:
        raise ProviderUnsupported("Linear issue creation needs a team, which a repository remote does not name")

    def comment_pull(self, ref: ItemRef, body: str) -> str | None:
        raise ProviderUnsupported("Linear has no pull requests")
