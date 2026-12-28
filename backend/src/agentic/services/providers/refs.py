"""URL and git-remote parsing for every supported issue/PR provider."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .base import ISSUE, PULL_REQUEST, ItemRef, RemoteRef

_LINEAR_IDENTIFIER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*-\d+$")
_JIRA_IDENTIFIER_RE = re.compile(r"^[A-Z][A-Z0-9_]*-\d+$")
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


def _github_hosts() -> tuple[str, ...]:
    return _configured_hosts("github_hosts", "github.com")


def _gitlab_hosts() -> tuple[str, ...]:
    return _configured_hosts("gitlab_hosts", "gitlab.com")


def _gitea_hosts() -> tuple[str, ...]:
    return _configured_hosts("gitea_hosts", "gitea.com,codeberg.org")


def _bitbucket_hosts() -> tuple[str, ...]:
    return _configured_hosts("bitbucket_hosts", "bitbucket.org")


def _azure_hosts() -> tuple[str, ...]:
    return _configured_hosts("azure_devops_hosts", "dev.azure.com")


def _jira_hosts() -> tuple[str, ...]:
    return _configured_hosts("jira_hosts", "")


def provider_hosts(provider_name: str) -> tuple[str, ...]:
    """The configured hostnames for one provider, for the provider catalog."""
    if provider_name == "github":
        return _github_hosts()
    if provider_name == "gitlab":
        return _gitlab_hosts()
    if provider_name == "gitea":
        return _gitea_hosts()
    if provider_name == "bitbucket":
        return _bitbucket_hosts()
    if provider_name == "azure_devops":
        return _azure_hosts()
    if provider_name == "jira":
        return _jira_hosts()
    if provider_name == "linear":
        return ("linear.app",)
    return ()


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
    if host not in _github_hosts() or len(segments) < 4:
        return None
    owner, repo, path_kind, number = segments[:4]
    if path_kind not in ("issues", "pull") or not number.isdigit():
        return None
    kind = PULL_REQUEST if path_kind == "pull" else ISSUE
    external_id = f"{owner}/{repo}#{number}" if host == "github.com" else f"{host}/{owner}/{repo}#{number}"
    return ItemRef(
        provider="github",
        host=host,
        owner=owner,
        repo=repo,
        kind=kind,
        number=number,
        external_id=external_id,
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


def _parse_bitbucket_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if host == "bitbucket.org":
        if len(segments) < 4:
            return None
        owner, repo, path_kind, number = segments[:4]
        if path_kind not in ("pull-requests", "issues") or not number.isdigit():
            return None
        kind = PULL_REQUEST if path_kind == "pull-requests" else ISSUE
        return ItemRef(
            provider="bitbucket",
            host=host,
            owner=owner,
            repo=repo,
            kind=kind,
            number=number,
            external_id=f"{host}/{owner}/{repo}#{number}",
            url=str(url or "").strip(),
        )
    if host not in _bitbucket_hosts():
        return None
    # Bitbucket Server / Data Center: /projects/KEY/repos/slug/pull-requests/1
    if (
        len(segments) >= 6
        and segments[0].lower() == "projects"
        and segments[2].lower() == "repos"
        and segments[4].lower() == "pull-requests"
        and segments[5].isdigit()
    ):
        owner, repo, number = segments[1], segments[3], segments[5]
        return ItemRef(
            provider="bitbucket",
            host=host,
            owner=owner,
            repo=repo,
            kind=PULL_REQUEST,
            number=number,
            external_id=f"{host}/{owner}/{repo}#{number}",
            url=str(url or "").strip(),
        )
    return None


def _parse_azure_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    is_dev = host in _azure_hosts()
    is_visual = host.endswith(".visualstudio.com")
    if not is_dev and not is_visual:
        return None
    number = ""
    if is_visual:
        org = host.split(".", 1)[0]
        if (
            len(segments) >= 4
            and segments[1].lower() == "_workitems"
            and segments[2].lower() == "edit"
            and segments[3].isdigit()
        ):
            return _azure_issue_ref(org, segments[0], segments[3], url)
        if len(segments) >= 5 and segments[1].lower() == "_git" and segments[3].lower() == "pullrequest":
            number = segments[4]
            repo = segments[2]
            owner = f"{org}/{segments[0]}"
        elif len(segments) >= 4 and segments[-2].lower() == "pullrequest":
            number = segments[-1]
            git_index = segments.index("_git") if "_git" in segments else -1
            if git_index < 1:
                return None
            owner = f"{org}/{segments[0]}"
            repo = segments[git_index + 1]
        else:
            return None
    else:
        if (
            len(segments) >= 5
            and segments[2].lower() == "_workitems"
            and segments[3].lower() == "edit"
            and segments[4].isdigit()
        ):
            return _azure_issue_ref(segments[0], segments[1], segments[4], url)
        if len(segments) >= 6 and segments[2].lower() == "_git" and segments[4].lower() == "pullrequest":
            number = segments[5]
            owner = f"{segments[0]}/{segments[1]}"
            repo = segments[3]
        else:
            return None
    if not number.isdigit():
        return None
    return ItemRef(
        provider="azure_devops",
        host="dev.azure.com",
        owner=owner,
        repo=repo,
        kind=PULL_REQUEST,
        number=number,
        external_id=f"dev.azure.com/{owner}/{repo}#{number}",
        url=str(url or "").strip(),
    )


def _azure_issue_ref(org: str, project: str, number: str, url: str) -> ItemRef:
    owner = f"{org}/{project}"
    return ItemRef(
        provider="azure_devops",
        host="dev.azure.com",
        owner=owner,
        repo="",
        kind=ISSUE,
        number=number,
        external_id=f"dev.azure.com/{owner}#{number}",
        url=str(url or "").strip(),
    )


def _parse_jira_url(url: str) -> ItemRef | None:
    parts = _url_parts(url)
    if parts is None:
        return None
    host, segments = parts
    if not host.endswith(".atlassian.net") and host not in _jira_hosts():
        return None
    for index, segment in enumerate(segments):
        if segment.lower() != "browse" or index + 1 >= len(segments):
            continue
        identifier = segments[index + 1].upper()
        if not _JIRA_IDENTIFIER_RE.match(identifier):
            continue
        owner = host.split(".", 1)[0] if host.endswith(".atlassian.net") else ""
        return ItemRef(
            provider="jira",
            host=host,
            owner=owner,
            repo="",
            kind=ISSUE,
            number=identifier,
            external_id=f"{host}/{identifier}",
            url=str(url or "").strip(),
        )
    return None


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
    for parser in (
        _parse_github_url,
        _parse_gitlab_url,
        _parse_gitea_url,
        _parse_bitbucket_url,
        _parse_azure_url,
        _parse_jira_url,
        _parse_linear_url,
    ):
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


def _parse_azure_remote(host: str, segments: list[str]) -> RemoteRef | None:
    if host == "ssh.dev.azure.com":
        if len(segments) >= 4 and segments[0].lower() == "v3":
            return RemoteRef(
                provider="azure_devops",
                host="dev.azure.com",
                owner=f"{segments[1]}/{segments[2]}",
                repo=segments[3],
            )
        return None
    if "_git" not in segments:
        return None
    index = segments.index("_git")
    if index + 1 >= len(segments):
        return None
    repo = segments[index + 1]
    if host.endswith(".visualstudio.com"):
        org = host.split(".", 1)[0]
        project = segments[min(index - 1, 0)] if index else ""
        return RemoteRef(provider="azure_devops", host="dev.azure.com", owner=f"{org}/{project}", repo=repo)
    owner = "/".join(segments[:index])
    return RemoteRef(provider="azure_devops", host="dev.azure.com", owner=owner, repo=repo)


def parse_remote(remote_url: str | None) -> RemoteRef | None:
    """Parse a git remote URL into the repository it names on a supported provider."""
    parts = _split_remote(remote_url)
    if parts is None:
        return None
    host, segments = parts
    if host in _github_hosts():
        return RemoteRef(provider="github", host=host, owner=segments[0], repo=segments[1])
    if host in _gitlab_hosts():
        owner = "/".join(segments[:-1])
        return RemoteRef(provider="gitlab", host=host, owner=owner, repo=segments[-1])
    if host in _gitea_hosts():
        return RemoteRef(provider="gitea", host=host, owner=segments[0], repo=segments[1])
    if host == "bitbucket.org" or host in _bitbucket_hosts():
        if host == "bitbucket.org":
            owner, repo = segments[0], segments[1]
        elif segments[0].lower() == "scm" and len(segments) >= 3:
            owner, repo = segments[1], segments[2]
        else:
            owner, repo = segments[0], segments[1]
        return RemoteRef(provider="bitbucket", host=host, owner=owner, repo=repo)
    if host in _azure_hosts() or host.endswith(".visualstudio.com") or host == "ssh.dev.azure.com":
        return _parse_azure_remote(host, segments)
    return None
