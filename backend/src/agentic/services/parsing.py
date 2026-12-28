"""Side-effectful helpers, grouped by purpose."""

from __future__ import annotations

import re
from pathlib import Path

from .providers import refs as provider_refs

GITHUB_RE = re.compile(r"github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/(?P<kind>issues|pull)/(?P<num>\d+)")


SLACK_RE = re.compile(r"https://(?P<workspace>[^./]+)\.slack\.com/archives/(?P<channel>[^/]+)/p(?P<ts>\d+)")

# A Slack channel, group, or direct message id.
SLACK_CHANNEL_ID_RE = re.compile(r"^[CDG][A-Z0-9]{5,}$", re.IGNORECASE)


def looks_like_slack_channel_id(value: str | None) -> bool:
    """True for a Slack channel id (``C``, ``D``, or ``G`` plus alphanumerics)."""
    return bool(SLACK_CHANNEL_ID_RE.match((value or "").strip()))


def slack_external_id(channel: str, ts: str) -> str:
    """A Slack thread's dedup key: its channel and its dotless timestamp.

    Both ``1700000000.123456`` and the ``1700000000123456`` in a permalink
    become ``C123:1700000000123456``.
    """
    return f"{channel}:{ts.replace('.', '')}"


def parse_github(url: str) -> dict[str, str] | None:
    match = GITHUB_RE.search(url or "")
    if not match:
        return None
    kind = "pull_request" if match.group("kind") == "pull" else "issue"
    return {
        "owner": match.group("owner"),
        "repo": match.group("repo"),
        "kind": kind,
        "number": match.group("num"),
        "external_id": f"{match.group('owner')}/{match.group('repo')}#{match.group('num')}",
    }


def parse_issue_url(url: str | None) -> dict[str, str] | None:
    """Parse an issue/PR URL from any supported provider into its coordinates."""
    ref = provider_refs.parse_item_url(url or "")
    if ref is None:
        return None
    return {
        "provider": ref.provider,
        "host": ref.host,
        "owner": ref.owner,
        "repo": ref.repo,
        "kind": ref.kind,
        "number": ref.number,
        "external_id": ref.external_id,
    }


def parse_slack(url: str) -> dict[str, str] | None:
    match = SLACK_RE.search(url or "")
    if not match:
        return None
    ts = match.group("ts")
    return {
        "channel": match.group("channel"),
        "ts": f"{ts[:10]}.{ts[10:]}",
        "workspace": match.group("workspace"),
        "external_id": slack_external_id(match.group("channel"), ts),
    }


GOOGLE_DOC_RE = re.compile(r"https?://(?:docs|drive)\.google\.com/[^/]+/d/([A-Za-z0-9_-]+)")


URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://\S+$")


BARE_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9\-]*[a-z0-9])?(?:\.[a-z0-9\-]+)+(?:[/?#]\S*)?$", re.IGNORECASE)


def looks_like_url(value: str | None) -> bool:
    """True when the value looks like a URL (scheme, or a bare domain)."""
    text = (value or "").strip()
    if not text or any(char.isspace() for char in text):
        return False
    return bool(URL_SCHEME_RE.match(text) or BARE_HOST_RE.match(text))


# A filesystem path the user typed: absolute, home-relative, explicit relative,
# a Windows drive, or a UNC share. A relative path without a marker is only
# taken as a path when it exists on the server.
PATH_PREFIX_RE = re.compile(r"^(?:~[/\\]|/|\.{1,2}[/\\]|[A-Za-z]:[/\\]|\\\\)")


def _strip_file_scheme(text: str) -> str:
    if text.lower().startswith("file://"):
        return text[7:]
    return text


def looks_like_path(value: str | None) -> bool:
    """True when the value is a filesystem path rather than a URL or text."""
    text = _strip_file_scheme((value or "").strip())
    if not text or "\n" in text or "\r" in text:
        return False
    if looks_like_url(text):
        return False
    if PATH_PREFIX_RE.match(text):
        return True
    # A bare relative path is ambiguous with prose, so only an existing one counts.
    try:
        return Path(text).expanduser().exists()
    except (OSError, ValueError):
        return False


def parse_path(value: str | None) -> dict[str, str] | None:
    """Resolve a typed path to an absolute path and its kind.

    A missing path is still returned (with an empty kind), so a reference to a
    file that is not there yet can be captured; a fetch reports it as missing.
    """
    text = _strip_file_scheme((value or "").strip())
    if not looks_like_path(text):
        return None
    try:
        path = Path(text).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    kind = "directory" if path.is_dir() else "file" if path.is_file() else ""
    return {"path": str(path), "kind": kind}
