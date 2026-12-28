"""URL and git-remote parsing for every supported issue/PR provider."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .base import ISSUE, PULL_REQUEST, ItemRef, RemoteRef

_LINEAR_IDENTIFIER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*-\d+$")
_SCP_REMOTE_RE = re.compile(r"^(?:[^@/\s]+@)?(?P<host>[^:/\s]+):(?P<path>.+)$")


def _hosts(value: str | None) -> tuple[str, ...]:
    hosts: list[str] = []
    for part in str(value or "").split(","):
        host = part.strip().lower()
        if host and host not in hosts:
            hosts.append(host)
    return tuple(hosts)


def _configured_hosts(key: str, default: str) -> tuple[str, ...]:
    from ... import settings_store

    return _hosts(settings_store.runtime_setting(key) or default)


def _gitlab_hosts() -> tuple[str, ...]:
    return _configured_hosts("gitlab_hosts", "gitlab.com")


def _gitea_hosts() -> tuple[str, ...]:
    return _configured_hosts("gitea_hosts", "gitea.com")


def _url_parts(url: str) -> tuple[str, list[str]] | None:
    text = str(url or "").strip()
    if not text:
        return None
    if "://" not in text:
        text = f"https://{text}"
    try:
        parsed = urlsplit(text)
    except ValueError:
        return None
    host = parsed.netloc.rsplit("@", 1)[-1].split(":", 1)[0].lower()
    if not host:
        return None
    path = parsed.path.strip("/")
    segments = [segment for segment in path.split("/") if segment]
    return host, segments


def _strip_git(path: str) -> str:
    return path[:-4] if path.lower().endswith(".git") else path


def _parse_github_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if host != "github.com" or len(segments) < 4:
        return None
    owner, repo, path_kind, number = segments[:4]
    if path_kind not in ("issues", "pull") or not number.isdigit():
        return None
    kind = PULL_REQUEST if path_kind == "pull" else ISSUE
    return ItemRef(
        provider="github",
        host=host,
        owner=owner,
        repo=repo,
        kind=kind,
        number=number,
        external_id=f"{owner}/{repo}#{number}",
        url=str(url or "").strip(),
    )


def _parse_gitlab_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if host not in _gitlab_hosts():
        return None
    for index in range(len(segments) - 1, 1, -1):
        marker = segments[index]
        number = segments[index + 1] if index + 1 < len(segments) else ""
        if marker not in ("issues", "merge_requests") or not number.isdigit():
            continue
        project_segments = segments[:index]
        if project_segments and project_segments[-1] == "-":
            project_segments = project_segments[:-1]
        if len(project_segments) < 2:
            return None
        owner = "/".join(project_segments[:-1])
        repo = project_segments[-1]
        kind = PULL_REQUEST if marker == "merge_requests" else ISSUE
        return ItemRef(
            provider="gitlab",
            host=host,
            owner=owner,
            repo=repo,
            kind=kind,
            number=number,
            external_id=f"{host}/{owner}/{repo}#{number}",
            url=str(url or "").strip(),
        )
    return None


def _parse_gitea_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if host not in _gitea_hosts() or len(segments) < 4:
        return None
    owner, repo, path_kind, number = segments[:4]
    if path_kind not in ("issues", "pulls") or not number.isdigit():
        return None
    kind = PULL_REQUEST if path_kind == "pulls" else ISSUE
    return ItemRef(
        provider="gitea",
        host=host,
        owner=owner,
        repo=repo,
        kind=kind,
        number=number,
        external_id=f"{host}/{owner}/{repo}#{number}",
        url=str(url or "").strip(),
    )


def _parse_linear_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if host != "linear.app" and not host.endswith(".linear.app"):
        return None
    for index, segment in enumerate(segments):
        if segment != "issue" or index + 1 >= len(segments):
            continue
        identifier = segments[index + 1]
        if not _LINEAR_IDENTIFIER_RE.match(identifier):
            continue
        workspace = segments[index - 1] if index > 0 else ""
        return ItemRef(
            provider="linear",
            host="linear.app",
            owner=workspace,
            repo="",
            kind=ISSUE,
            number=identifier,
            external_id=f"linear.app/{workspace}/{identifier}" if workspace else f"linear.app/{identifier}",
            url=str(url or "").strip(),
        )
    return None


def parse_item_url(url: str | None) -> ItemRef | None:
    """Parse an issue or PR URL for any supported provider."""
    text = str(url or "").strip()
    if not text:
        return None
    for parser in (_parse_github_url, _parse_gitlab_url, _parse_gitea_url, _parse_linear_url):
        ref = parser(text)
        if ref is not None:
            return ref
    return None


def _split_remote(remote_url: str | None) -> tuple[str, list[str]] | None:
    text = str(remote_url or "").strip()
    if not text:
        return None
    host = ""
    path = ""
    if "://" in text:
        try:
            parsed = urlsplit(text)
        except ValueError:
            return None
        host = parsed.netloc.rsplit("@", 1)[-1].split(":", 1)[0].lower()
        path = parsed.path.strip("/")
    else:
        match = _SCP_REMOTE_RE.match(text)
        if not match:
            return None
        host = match.group("host").lower()
        path = match.group("path").strip("/")
    path = path.split("?", 1)[0].split("#", 1)[0]
    segments = [segment for segment in path.split("/") if segment]
    if segments:
        segments[-1] = _strip_git(segments[-1])
    if not host or len(segments) < 2:
        return None
    return host, segments


def parse_remote(remote_url: str | None) -> RemoteRef | None:
    """Parse a git remote URL into the repository it names on a supported provider."""
    parts = _split_remote(remote_url)
    if parts is None:
        return None
    host, segments = parts
    if host == "github.com":
        return RemoteRef(provider="github", host=host, owner=segments[0], repo=segments[1])
    if host in _gitlab_hosts():
        owner = "/".join(segments[:-1])
        return RemoteRef(provider="gitlab", host=host, owner=owner, repo=segments[-1])
    if host in _gitea_hosts():
        return RemoteRef(provider="gitea", host=host, owner=segments[0], repo=segments[1])
    return None
