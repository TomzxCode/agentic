"""Side-effectful helpers, grouped by purpose."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from ..parallel import run_parallel
from . import shell
from .parsing import parse_github, parse_issue_url

log = structlog.get_logger(__name__)


GITHUB_REPO_RE = re.compile(r"github\.com[/:]([^/\s]+)/([^/\s#?]+?)(?:\.git)?(?:[/\s#?]|$)")


def github_owner_repo(value: str | None) -> tuple[str, str] | None:
    """Extract (owner, repo) from a GitHub URL or a git remote (https or ssh)."""
    match = GITHUB_REPO_RE.search(value or "")
    if not match:
        return None
    return match.group(1), match.group(2)


def _repo_spec(owner: str, repo: str, host: str = "github.com") -> str:
    """The repository selector gh and ghx take (host-prefixed off github.com)."""
    host = (host or "github.com").strip().lower()
    if host == "github.com":
        return f"{owner}/{repo}"
    return f"{host}/{owner}/{repo}"


def list_github_issues(
    owner: str, repo: str, state: str = "open", limit: int = 20, host: str = "github.com"
) -> list[dict[str, Any]] | None:
    """List issues for a repository via ghx. None on failure."""
    limit = max(1, min(limit, 1000))
    # ghx's --json is a boolean that emits the whole object list.
    raw = shell._run_cli(
        [
            "ghx",
            "issue",
            "list",
            "--repo",
            _repo_spec(owner, repo, host),
            "--state",
            state,
            "--limit",
            str(limit),
            "--json",
        ],
        timeout=60,
    )
    if not raw:
        return None
    issues: list[dict[str, Any]] = []
    for issue in json.loads(raw):
        issues.append(
            {
                "number": issue.get("number"),
                "title": issue.get("title") or "",
                "url": issue.get("url") or "",
                "state": issue.get("state") or "",
                "author": (issue.get("author") or {}).get("login"),
                "labels": [label.get("name") for label in issue.get("labels") or [] if isinstance(label, dict)],
                "body": issue.get("body") or "",
            }
        )
    return issues


def list_github_pulls(
    owner: str, repo: str, state: str = "open", limit: int = 100, host: str = "github.com"
) -> list[dict[str, Any]] | None:
    """List a repository's pull requests via ghx. None on failure."""
    limit = max(1, min(limit, 1000))
    raw = shell._run_cli(
        [
            "ghx",
            "pr",
            "list",
            "--repo",
            _repo_spec(owner, repo, host),
            "--state",
            state,
            "--limit",
            str(limit),
            "--json",
            "number,title,url,state,isDraft,mergedAt,createdAt,author,labels",
        ],
        timeout=90,
    )
    if not raw:
        return None
    pulls: list[dict[str, Any]] = []
    for pull in json.loads(raw):
        number = pull.get("number")
        if number is None:
            continue
        pulls.append(
            {
                "kind": "pr",
                "number": number,
                "title": pull.get("title") or "",
                "url": pull.get("url") or "",
                "state": pull.get("state") or "",
                # ghx reports an open draft only through this flag; the state
                # alone cannot tell it apart from a plain open pull request.
                "is_draft": bool(pull.get("isDraft")),
                # Set once a pull request is merged; null for issues and open PRs.
                "merged_at": pull.get("mergedAt"),
                # The object's own creation time, so a refresh policy can age it.
                "created_at": pull.get("createdAt"),
                "author": (pull.get("author") or {}).get("login"),
                "labels": [label.get("name") for label in pull.get("labels") or [] if isinstance(label, dict)],
            }
        )
    return pulls


def refresh_github_cache(
    owner: str, repo: str, timeout: int = 300, types: str = "both", host: str = "github.com"
) -> bool:
    """Refresh a repository's issues and PRs through ghx.

    ``ghx cache`` runs a delta fetch from the last cache write, so an unchanged
    repository costs a few small requests and a changed one picks up what
    changed. It is never a full re-fetch: the repository view's "refresh all"
    and the My PRs read both want current data, not a forced re-download.
    ``types`` narrows the fetch to ``"issues"`` or ``"prs"`` when the caller
    reads only one of them.

    That delta only holds for a repository whose cache a run has completed. On
    any other repository ghx walks the whole history, which takes minutes or
    hours, so a caller on a request path checks ``list_cached_repositories``
    first.
    """
    argv = ["ghx", "cache", "--repo", _repo_spec(owner, repo, host)]
    if types != "both":
        argv += ["--type", types]
    return shell._run_cli(argv, timeout=timeout) is not None


#: The ``ghx repo list --json`` fields that tell a warmable cache apart.
_REPO_CACHE_FIELDS = "nameWithOwner,cachedAt"


def list_cached_repositories(timeout: int = 30) -> set[str] | None:
    """The repositories whose ghx cache a ``ghx cache`` run has completed.

    Only these refresh cheaply. A repository with no cache metadata (its items
    written by list and view reads alone) or a cache record with no completed
    run makes ``ghx cache`` walk the whole history, which a page load must
    never start. The result is lowercased ``owner/name`` so a caller can match
    it against a remote URL whose casing differs. None when ghx could not
    answer, which callers read as "nothing is warmable", the safe direction.
    """
    raw = shell._run_cli(["ghx", "repo", "list", "--json", _REPO_CACHE_FIELDS], timeout=timeout)
    if not raw:
        return None
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(rows, list):
        return None
    cached: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("nameWithOwner") or "").strip()
        cached_at = str(row.get("cachedAt") or "").strip()
        # A cache record with no completed run carries the zero instant.
        if not name or not cached_at or cached_at.startswith("0001-01-01"):
            continue
        cached.add(name.lower())
    return cached


def list_github_repo_items(
    owner: str, repo: str, state: str = "all", limit: int = 1000, host: str = "github.com"
) -> dict[str, Any] | None:
    """Every issue and pull request of a repository via ghx, tagged with its kind.

    Returns ``{"items": [...], "failed": [...]}`` where ``failed`` names each
    kind ghx could not list ("issues", "pull requests"), so a partial failure is
    visible rather than reading as an empty section. None only when both kinds
    fail. The two listings are independent, so they run together.
    """
    issues, pulls = run_parallel(
        [
            lambda: list_github_issues(owner, repo, state=state, limit=limit, host=host),
            lambda: list_github_pulls(owner, repo, state=state, limit=limit, host=host),
        ]
    )
    if issues is None and pulls is None:
        return None
    failed = []
    if issues is None:
        failed.append("issues")
    if pulls is None:
        failed.append("pull requests")
    # The listing only needs the metadata; an issue body would bloat the payload.
    listed_issues = [{**issue, "kind": "issue"} for issue in issues or [] if issue.get("number") is not None]
    for entry in listed_issues:
        entry.pop("body", None)
    return {"items": listed_issues + list(pulls or []), "failed": failed}


def fetch_github_issue(
    owner: str, repo: str, number: object, kind: str = "issue", host: str = "github.com"
) -> dict[str, Any] | None:
    """Fetch a single issue or PR via ghx. None on failure."""
    sub = "pr" if kind == "pull_request" else "issue"
    raw = shell._run_cli(["ghx", sub, "view", str(number), "--repo", _repo_spec(owner, repo, host), "--json"])
    if not raw:
        return None
    data = json.loads(raw)
    return {
        "number": data.get("number"),
        "title": data.get("title") or "",
        "url": data.get("url") or "",
        "state": data.get("state") or "",
        # ghx exposes the draft flag only on pull requests; the state alone
        # cannot distinguish an open draft from an open PR.
        "is_draft": bool(data.get("isDraft")),
        # Set only once a pull request is merged; null for issues and open PRs.
        "merged_at": data.get("mergedAt"),
        # GitHub's review decision for a pull request (APPROVED,
        # CHANGES_REQUESTED, REVIEW_REQUIRED, or null), so a reader can tell an
        # already-approved pull request from one still awaiting reviews. Null
        # for issues and for a repository whose branch requires no reviews.
        "review_decision": str(data.get("reviewDecision") or ""),
        # The head commit, so a consumer can tell which commit a run targets.
        # Only pull requests have one.
        "head_sha": data.get("headRefOid") or "",
        # The object's own creation time, so a refresh policy can age it.
        "created_at": data.get("createdAt"),
        "author": (data.get("author") or {}).get("login"),
        "labels": [label.get("name") for label in data.get("labels") or [] if isinstance(label, dict)],
        "body": data.get("body") or "",
        "people": github_people(data),
    }


#: Review states that decide a reviewer's standing on the PR. A later plain
#: comment does not override an approval, a change request, or a dismissal.
_DECISIVE_REVIEW_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "DISMISSED"})


@dataclass(frozen=True)
class PullRequestReviewers:
    """A pull request's reviewers and the ghx record they were read from.

    The record rides along so a reader that also needs the pull request's own
    fields (the auto-poke next time) does not have to ask ghx again.
    """

    reviewers: list[dict[str, Any]]
    record: dict[str, Any]


def fetch_github_pull_record(owner: str, repo: str, number: object, host: str = "github.com") -> dict[str, Any] | None:
    """One pull request's raw ghx record, or None when the read could not run."""
    raw = shell._run_cli(
        ["ghx", "pr", "view", str(number), "--repo", _repo_spec(owner, repo, host), "--json"],
        timeout=60,
    )
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def fetch_github_pull_review_reference(
    owner: str, repo: str, number: object, host: str = "github.com"
) -> datetime | None:
    """When the pull request's review wait started, or None when it is unknown.

    This is the latest ready-for-review event, falling back to the opening time,
    the same reference the review SLOs use.
    """
    record = fetch_github_pull_record(owner, repo, number, host=host)
    if record is None:
        return None
    return _optional_instant(_ready_for_review_at(record)) or _optional_instant(record.get("createdAt"))


def fetch_github_pull_reviewers_with_record(
    owner: str, repo: str, number: object, host: str = "github.com"
) -> PullRequestReviewers | None:
    """A pull request's reviewers and the raw ghx record, or None on failure."""
    data = fetch_github_pull_record(owner, repo, number, host=host)
    if data is None:
        return None
    author = str((data.get("author") or {}).get("login") or "").strip().lower()
    reviewers: dict[str, dict[str, Any]] = {}
    for review in data.get("reviews") or []:
        if not isinstance(review, dict):
            continue
        login = (review.get("author") or {}).get("login")
        if not login or str(login).strip().lower() == author:
            continue
        state = str(review.get("state") or "").upper()
        submitted_at = review.get("submittedAt")
        current = reviewers.get(str(login).lower())
        if current is None:
            reviewers[str(login).lower()] = {
                "login": str(login),
                "state": state,
                "submitted_at": submitted_at,
                "requested": False,
            }
            continue
        if submitted_at and (not current["submitted_at"] or str(submitted_at) > str(current["submitted_at"])):
            current["submitted_at"] = submitted_at
        if state in _DECISIVE_REVIEW_STATES or current["state"] not in _DECISIVE_REVIEW_STATES:
            current["state"] = state
    for request in data.get("reviewRequests") or []:
        # A team request names a team, not a person, so only user requests are
        # listed: a reviewer row has someone a poke can reach.
        if not isinstance(request, dict) or request.get("type") != "User":
            continue
        login = request.get("login")
        if not login or str(login).strip().lower() == author:
            continue
        current = reviewers.get(str(login).lower())
        if current is None:
            reviewers[str(login).lower()] = {
                "login": str(login),
                "state": "PENDING",
                "submitted_at": None,
                "requested": True,
            }
        else:
            current["state"] = "PENDING"
            current["requested"] = True
    return PullRequestReviewers(reviewers=list(reviewers.values()), record=data)


def approve_github_pull_request(
    owner: str, repo: str, number: int | str, body: str = "", host: str = "github.com"
) -> str | None:
    """Approve a pull request with `gh`. None on success, otherwise the error.

    ghx reads from its cache and has no direct approve command, so this write
    goes through `gh` like issue creation does. GitHub still decides the pull
    request's review decision: an approval from the user does not make it
    APPROVED while another required review is missing.
    """
    cmd = ["gh", "pr", "review", str(number), "--repo", _repo_spec(owner, repo, host), "--approve"]
    if body.strip():
        cmd += ["--body", body]
    result = shell.run_cli_raw(cmd)
    if result is None:
        log.info("github pull approve failed", error="gh is not installed")
        return "gh is not installed"
    if result.returncode != 0:
        error = result.stderr.strip() or "gh could not approve the pull request"
        log.info("github pull approve failed", pr=(owner, repo, int(number)), error=error)
        return error
    return None


def comment_github_pull_request(
    owner: str, repo: str, number: int | str, body: str, host: str = "github.com"
) -> str | None:
    """Add a top-level comment to a pull request with `ghx`. None on success.

    ghx writes the comment and keeps it in its own cache, so the conversation
    reads the same in the app's ghx view. A comment that could not be posted
    returns the reason instead of reading as a silent success.
    """
    result = shell.run_cli_raw(
        ["ghx", "pr", "comment", str(number), "--repo", _repo_spec(owner, repo, host), "--body", body],
    )
    if result is None:
        log.info("github pull comment failed", error="ghx is not installed")
        return "ghx is not installed"
    if result.returncode != 0:
        error = result.stderr.strip() or "ghx could not comment on the pull request"
        log.info("github pull comment failed", pr=(owner, repo, int(number)), error=error)
        return error
    return None


def create_github_issue(
    owner: str, repo: str, title: str, body: str = "", host: str = "github.com"
) -> dict[str, Any] | None:
    """Create an issue in a repository with `gh`. None on failure.

    ghx has no issue-create command, so creating one goes through `gh` instead.
    `gh issue create` prints the new issue's URL.
    """
    result = shell.run_cli_raw(
        ["gh", "issue", "create", "--repo", _repo_spec(owner, repo, host), "--title", title, "--body", body],
    )
    if result is None:
        log.info("github issue create failed", error="gh is not installed")
        return None
    if result.returncode != 0:
        log.info("github issue create failed", error=result.stderr.strip())
        return None
    url = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    parsed = parse_github(url) or parse_issue_url(url)
    match = re.search(r"/(\d+)(?:/|$)", url)
    number = parsed["number"] if parsed else (match.group(1) if match else None)
    if number is None:
        return None
    return {
        "number": int(number),
        "title": title,
        "url": url,
        "state": "OPEN",
        "body": body,
    }


def github_people(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The people named by a ghx issue/PR payload: author, assignees, commenters.

    Each person carries a ``handle`` (the GitHub login), which is the identity
    used to de-duplicate them in the people directory.
    """
    people: list[dict[str, Any]] = []

    def add(login: object) -> None:
        if login:
            people.append({"name": str(login), "handle": str(login), "source": "github"})

    add((data.get("author") or {}).get("login"))
    for assignee in data.get("assignees") or []:
        if isinstance(assignee, dict):
            add(assignee.get("login"))
    for comment in data.get("comments") or []:
        if isinstance(comment, dict):
            add((comment.get("author") or {}).get("login"))
    return dedupe_people(people)


def dedupe_people(people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first entry per handle (or name), case-insensitively."""
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for person in people:
        key = str(person.get("handle") or person.get("name") or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(person)
    return result


_cached_github_login: str | None = None


def detect_github_login() -> str:
    """The login ``gh`` stores for github.com, or "" when unavailable.

    Only a fallback for when no ``github_login`` is configured. ``gh config get``
    reads gh's own config, so it costs no API call and works offline. gh stores
    no user when authentication comes from ``GH_TOKEN`` or ``GITHUB_TOKEN``
    alone, which reads as empty. The result is cached for the process, so a
    re-login to another account needs a restart or an explicit setting; both are
    cheap for a single-user local tool.
    """
    global _cached_github_login
    if _cached_github_login is not None:
        return _cached_github_login
    raw = shell._run_cli(["gh", "config", "get", "-h", "github.com", "user"], timeout=15)
    _cached_github_login = (raw or "").strip()
    return _cached_github_login


# --- Cycle-time data -------------------------------------------------------
#
# ghx's cache carries the reviews and review requests these series need, but it
# only answers for repositories it has cached, and the panel covers every
# repository with a GitHub remote. Filling a cache walks a repository's whole
# history, so these two reads go straight to the GitHub GraphQL API through
# ``gh``: one query per repository for closed issues and one for merged pull
# requests, with every review and review request the PR received.

#: How long a repository's cycle-time data is reused before it is fetched again.
CYCLE_TIME_CACHE_SECONDS = 600

#: Merged PRs and closed issues the GraphQL search API will return, in total.
CYCLE_TIME_RESULT_LIMIT = 1000

_CYCLE_TIME_CACHE: dict[tuple[str, str, str], tuple[datetime, dict[str, list[dict[str, Any]]]]] = {}

_ISSUES_QUERY = """
query($owner: String!, $repo: String!, $since: DateTime!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    issues(
      first: 100
      after: $endCursor
      filterBy: {since: $since, states: [CLOSED]}
      orderBy: {field: UPDATED_AT, direction: DESC}
    ) {
      pageInfo { hasNextPage endCursor }
      nodes { number createdAt closedAt }
    }
  }
}
"""

_PULLS_QUERY = """
query($owner: String!, $repo: String!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequests(first: 100, after: $endCursor, states: [MERGED], orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        createdAt
        updatedAt
        mergedAt
        reviews(first: 100) {
          nodes { author { login } state submittedAt }
        }
        timelineItems(first: 100, itemTypes: [REVIEW_REQUESTED_EVENT]) {
          nodes {
            ... on ReviewRequestedEvent {
              createdAt
              requestedReviewer { ... on User { login } }
            }
          }
        }
      }
    }
  }
}
"""


def _graphql(
    query: str,
    variables: dict[str, Any],
    typed: frozenset[str] | set[str] = frozenset(),
) -> dict[str, Any] | None:
    """Run one GraphQL query through ``gh``. None when it could not run.

    ``gh`` sends ``-f`` values as strings and ``-F`` ones as literals, so a
    non-string variable (an Int, a Bool) must be named in ``typed``.
    """
    cmd = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        if value is None:
            continue
        cmd.extend(["-F" if key in typed else "-f", f"{key}={value}"])
    raw = shell._run_cli(cmd, timeout=120)
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("errors"):
        log.warning("github graphql error", errors=payload.get("errors"))
        return None
    return payload


def _paginate_connection(
    query: str,
    variables: dict[str, Any],
    connection: Any,
    limit: int = CYCLE_TIME_RESULT_LIMIT,
    stop: Callable[[list[dict[str, Any]]], bool] | None = None,
) -> list[dict[str, Any]] | None:
    """Follow a connection's cursor until it is exhausted or ``limit`` rows are read.

    ``stop`` sees each page's nodes and returns True when nothing older can be
    wanted; the page it stopped on is still included.
    """
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    while len(rows) < limit:
        payload = _graphql(query, {**variables, "endCursor": cursor})
        if payload is None:
            return None
        try:
            node = connection(payload)
            page_info = node.get("pageInfo") or {}
            nodes = node.get("nodes") or []
            rows.extend(nodes)
        except (KeyError, TypeError, AttributeError):
            return None
        if not page_info.get("hasNextPage"):
            break
        if stop is not None and nodes and stop(nodes):
            break
        cursor = page_info.get("endCursor")
        if not cursor:
            break
    return rows[:limit]


# --- The viewer's own open pull requests ------------------------------------
#
# ghx caches a repository's pull requests with the reviews, review requests,
# head-commit check rollup, review-thread counts, mergeability, closing issues,
# and description/commit timestamps the My PRs page shows, so this read goes
# through ghx like every other GitHub read instead of querying GraphQL itself.
# The rows come from the repositories the app knows, listed in one ghx call: a
# pull request in a repository neither side knows is out of scope rather than
# silently missed.

#: The most open pull requests one repository's lookup reads.
MY_PULLS_LIMIT = 500

#: The fields a My PRs row reads. ghx's --json takes a field list, so the
#: payload stays to what the row needs instead of the whole record.
_MY_PULLS_FIELDS = (
    "number,title,url,state,isDraft,createdAt,updatedAt,reviewDecision,author,reviews,reviewRequests,"
    "checks,reviewThreads,timeline,body,mergeable,mergeStateStatus,closingIssuesReferences,lastEditedAt,"
    "headCommittedAt"
)

#: A check rollup state, as the CI badge reads it. ``EXPECTED`` means a check is
#: required but has not reported yet, which GitHub shows as pending too.
_CI_STATES = {
    "SUCCESS": "success",
    "FAILURE": "failure",
    "ERROR": "failure",
    "PENDING": "pending",
    "EXPECTED": "pending",
}


def _ci_state(checks: object) -> str:
    """A ghx check rollup as success / pending / failure / none."""
    rollup = checks if isinstance(checks, dict) else {}
    return _CI_STATES.get(str(rollup.get("state") or "").upper(), "none")


def _thread_counts(record: dict[str, Any]) -> tuple[int, int]:
    """The PR's (unresolved, total) review threads.

    ghx counts the first hundred threads, so a busier pull request undercounts
    the open ones; the total comes from the connection and stays exact.
    """
    threads = record.get("reviewThreads") or {}
    if not isinstance(threads, dict):
        return 0, 0
    return int(threads.get("open") or 0), int(threads.get("total") or 0)


def _reviews(record: dict[str, Any]) -> list[dict[str, Any]]:
    """The pull request's submitted reviews, as ghx reports them."""
    reviews = record.get("reviews") or []
    if not isinstance(reviews, list):
        return []
    return [review for review in reviews if isinstance(review, dict)]


def _approvers(reviews: list[dict[str, Any]]) -> list[str]:
    """The logins whose latest decisive review approves the pull request.

    Only decisive reviews are read, so a later plain comment neither drops an
    approval nor adds an approver, and a dismissed review drops it.
    """
    latest: dict[str, str] = {}
    order: list[str] = []
    for review in reviews:
        login = str((review.get("author") or {}).get("login") or "")
        state = str(review.get("state") or "").upper()
        if not login or state not in _DECISIVE_REVIEW_STATES:
            continue
        key = login.lower()
        if key not in latest:
            order.append(login)
        latest[key] = state
    return [login for login in order if latest[login.lower()] == "APPROVED"]


def _was_reviewed(reviews: list[dict[str, Any]], author: str) -> bool:
    """Whether anyone other than the pull request's author submitted a review.

    A review is any submission, a comment included. A pending review is not a
    submission yet, and the author's own comments do not mean the pull request
    received a review.
    """
    author = author.strip().lower()
    for review in reviews:
        if str(review.get("state") or "").upper() == "PENDING":
            continue
        login = str((review.get("author") or {}).get("login") or "").strip().lower()
        if login and login != author:
            return True
    return False


def _requested_reviewers(record: dict[str, Any]) -> list[str]:
    """The logins (or team names) GitHub still lists as requested reviewers."""
    requests = record.get("reviewRequests") or []
    if not isinstance(requests, list):
        return []
    names: list[str] = []
    for request in requests:
        if not isinstance(request, dict):
            continue
        name = request.get("login") or request.get("name")
        if name and name not in names:
            names.append(str(name))
    return names


def _requested_reviewer_kinds(record: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The requested reviewers, split into individual users and teams.

    GitHub may satisfy a team request with one member's review, while a user
    request names the person whose review the pull request is waiting on. A
    reader that asks "has a reviewer been assigned?" must therefore look at the
    users a request names, not at the teams.
    """
    requests = record.get("reviewRequests") or []
    if not isinstance(requests, list):
        return [], []
    users: list[str] = []
    teams: list[str] = []
    for request in requests:
        if not isinstance(request, dict):
            continue
        if str(request.get("type") or "").lower() == "team":
            name = request.get("name") or request.get("login")
            if name and str(name) not in teams:
                teams.append(str(name))
            continue
        login = request.get("login")
        if login and str(login) not in users:
            users.append(str(login))
    return users, teams


def _ready_to_merge(row: dict[str, Any]) -> bool:
    """Whether GitHub considers the pull request mergeable right now.

    GitHub's own ``mergeStateStatus`` decides when it was read: only ``CLEAN``
    means every requirement is satisfied. When it could not be read, the row's
    other signals stand in, conservatively: an approved, green pull request
    with no open threads is ready.
    """
    if str(row.get("state") or "").upper() != "OPEN" or row.get("draft"):
        return False
    if row.get("mergeable") is False or row.get("merge_state") == "DIRTY":
        return False
    if row.get("merge_state"):
        return row["merge_state"] == "CLEAN"
    return (
        bool(row.get("approved"))
        and row.get("ci") not in ("failure", "pending")
        and not int(row.get("open_threads") or 0)
    )


def fetch_pull_row(
    owner: str, repo: str, number: object, login: str = "", host: str = "github.com"
) -> dict[str, Any] | None:
    """One pull request as a row with its current state, or None when unreadable."""
    record = fetch_github_pull_record(owner, repo, number, host=host)
    if record is None:
        return None
    return _pull_row(record, f"{owner}/{repo}", login)


def pr_slack_link(url: str, title: str) -> str:
    """The pull request as a Slack link: ``<url|title>`` with the title sanitized."""
    title = " ".join(str(title or "").split())
    # Slack's link label ends at "|", and the angle brackets delimit the link.
    for char in ("|", "<", ">"):
        title = title.replace(char, "-")
    return f"<{url}|{title}>" if title else f"<{url}>"


def _mergeable_flag(record: dict[str, Any]) -> bool | None:
    """GitHub's mergeability as a flag: True merges cleanly, False conflicts."""
    value = str(record.get("mergeable") or "").upper()
    if value == "MERGEABLE":
        return True
    if value == "CONFLICTING":
        return False
    return None


def _closing_issue_numbers(record: dict[str, Any]) -> list[int] | None:
    """The issue numbers the description closes, or None when ghx had no read."""
    values = record.get("closingIssuesReferences")
    if not isinstance(values, list):
        return None
    numbers: list[int] = []
    for entry in values:
        if not isinstance(entry, dict) or entry.get("number") is None:
            continue
        try:
            number = int(entry["number"])
        except (TypeError, ValueError):
            continue
        if number not in numbers:
            numbers.append(number)
    return numbers


def _description_freshness(record: dict[str, Any]) -> tuple[bool, bool | None]:
    """Whether the PR has a description, and whether it is current.

    The second value is None when the edit or commit time is unknown, so a
    reader does not report a stale description it cannot prove.
    """
    has_description = bool(str(record.get("body") or "").strip())
    if not has_description:
        return False, False
    edited = _optional_instant(record.get("lastEditedAt")) or _optional_instant(record.get("createdAt"))
    committed = _optional_instant(record.get("headCommittedAt"))
    if edited is None or committed is None:
        return True, None
    return True, edited >= committed


def _pull_row(record: dict[str, Any], repository: str, login: str = "") -> dict[str, Any] | None:
    """One ghx pull request record as the My PRs row, or None when it names no PR."""
    number = record.get("number")
    if not repository or number is None:
        return None
    decision = str(record.get("reviewDecision") or "")
    reviews = _reviews(record)
    open_threads, total_threads = _thread_counts(record)
    author = str((record.get("author") or {}).get("login") or login)
    requested_users, requested_teams = _requested_reviewer_kinds(record)
    author_key = author.strip().lower()
    linked_issues = _closing_issue_numbers(record)
    has_description, description_updated = _description_freshness(record)
    row = {
        "repository": repository,
        "number": int(number),
        "title": record.get("title") or "",
        "url": record.get("url") or "",
        "draft": bool(record.get("isDraft")),
        "state": str(record.get("state") or "").upper(),
        # The pull request's own branch and the one it targets: a base branch
        # that is another pull request's head branch makes the two a stack.
        "base_branch": str(record.get("baseRefName") or ""),
        "head_branch": str(record.get("headRefName") or ""),
        "created_at": record.get("createdAt"),
        "ready_for_review_at": _ready_for_review_at(record),
        "updated_at": record.get("updatedAt"),
        # The pull request's author, so a reader can tell the user's own PRs
        # from the ones they are only reviewing.
        "author": author,
        "review_decision": decision,
        # The decision is APPROVED only once the reviews the branch protection
        # requires are in, which is not the same as having one approval.
        "approved": decision == "APPROVED",
        "approvers": _approvers(reviews),
        "ci": _ci_state(record.get("checks")),
        "open_threads": open_threads,
        "threads_total": total_threads,
        # Whether anyone but the author has submitted a review, and who GitHub
        # still lists as requested reviewers; the inbox's review nudge reads both.
        "reviewed": _was_reviewed(reviews, author),
        "requested_reviewers": [
            name for name in _requested_reviewers(record) if name.strip().lower() != author.strip().lower()
        ],
        # The individual reviewers a review is still requested from, and the
        # teams a request names. A team request does not say which person owes
        # the review, so the two are kept apart.
        "requested_users": [login for login in requested_users if login.strip().lower() != author_key],
        "requested_teams": requested_teams,
        # GitHub facts ghx caches on the pull request itself. None means the
        # cached row predates the field, which is different from a pull request
        # that links no issue or has no description.
        "mergeable": _mergeable_flag(record),
        "merge_state": str(record.get("mergeStateStatus") or "").upper(),
        "linked_issues": linked_issues,
        "has_description": has_description,
        "description_updated": description_updated,
        "ready_to_merge": False,
    }
    row["ready_to_merge"] = _ready_to_merge(row)
    return row


def pull_row_from_record(record: dict[str, Any], repository: str, login: str = "") -> dict[str, Any] | None:
    """One ghx pull request record as the My PRs row.

    The reviewers read reuses this so the auto-poke next time counts from the
    same fields the auto-poke job does.
    """
    return _pull_row(record, repository, login)


def _optional_instant(value: object) -> datetime | None:
    """A ghx timestamp as a comparable instant, or None when it cannot be read."""
    text = str(value or "").replace("Z", "+00:00")
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _updated_at(value: object) -> datetime:
    """A ghx timestamp as a comparable instant, for the cross-repository sort."""
    return _optional_instant(value) or datetime.min.replace(tzinfo=UTC)


def _ready_for_review_at(record: dict[str, Any]) -> str | None:
    """When ghx's timeline last marked the pull request ready for review.

    A pull request opened ready has no such event, so the caller falls back to
    its opening time. None also stands for the empty timeline of a cache row
    written before ghx carried the field.
    """
    latest: datetime | None = None
    timeline = record.get("timeline")
    if not isinstance(timeline, list):
        return None
    for event in timeline:
        if not isinstance(event, dict) or event.get("kind") != "ready_for_review":
            continue
        text = str(event.get("createdAt") or "").replace("Z", "+00:00")
        if not text:
            continue
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        if latest is None or parsed > latest:
            latest = parsed
    return latest.isoformat() if latest else None


def list_my_open_pulls(
    repositories: list[str] | tuple[str, ...],
    login: str,
    limit: int = MY_PULLS_LIMIT,
) -> list[dict[str, Any]] | None:
    """The open pull requests authored by *login* across *repositories*.

    *repositories* are ``owner/name`` strings. Several repositories are read in
    one ``ghx pr list`` call, which ghx answers with an object keyed by
    repository label. When that call cannot run (one repository's cache is
    unreadable or its remote is gone), the repositories are read one at a time
    instead, so one bad repository neither fails nor hides the others: it is
    left out of the rows and named in a warning. None when ghx could not read
    any of them.
    """
    login = login.strip()
    if not login:
        return None
    wanted = list(dict.fromkeys(repo for repo in repositories if repo))
    if not wanted:
        return []
    rows = _list_my_pulls_together(wanted, login, limit) if len(wanted) > 1 else None
    if rows is not None:
        rows.sort(key=lambda row: _updated_at(row.get("updated_at")), reverse=True)
        return rows
    listings = run_parallel([lambda repo=repo: _list_my_pulls_in(repo, login, limit) for repo in wanted])
    failed = [repo for repo, rows in zip(wanted, listings, strict=True) if rows is None]
    if len(failed) == len(wanted):
        return None
    if failed:
        log.warning("my pulls lookup failed for some repositories", repositories=failed)
    rows = [row for listing in listings if listing for row in listing]
    rows.sort(key=lambda row: _updated_at(row.get("updated_at")), reverse=True)
    return rows


def _my_pulls_argv(repositories: list[str], login: str, limit: int) -> list[str]:
    """The ``ghx pr list`` argv reading *repositories* for *login*.

    ``--repo`` is repeated, which ghx answers with an object keyed by
    repository label when it was given more than once. ``--limit`` applies per
    repository, so the read keeps the same cap either way.
    """
    argv = ["ghx", "pr", "list"]
    for repository in repositories:
        argv += ["--repo", repository]
    return argv + [
        "--state",
        "open",
        "--author",
        login,
        "--limit",
        str(max(1, limit)),
        "--json",
        _MY_PULLS_FIELDS,
    ]


def _list_my_pulls_together(repositories: list[str], login: str, limit: int) -> list[dict[str, Any]] | None:
    """Every repository's open pull requests by *login*, in one ghx call.

    A repository whose cache ghx cannot answer from, or whose remote no longer
    resolves, fails the whole call, since ghx reports the first error and stops.
    None then, so the caller falls back to reading each repository on its own.
    """
    raw = shell._run_cli(_my_pulls_argv(repositories, login, limit), timeout=120)
    if not raw:
        return None
    try:
        listing = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(listing, dict):
        # One repository would answer with a bare array, which this read never
        # asks for; anything else is not the multi-repository shape.
        return None
    # ghx's label is the ``owner/name`` given on the command line (a host
    # prefix only appears for a non-GitHub host), so an unrecognized key is
    # still a usable repository string.
    by_label = {repository.lower(): repository for repository in repositories}
    rows: list[dict[str, Any]] = []
    for label, records in listing.items():
        repository = by_label.get(str(label).lower(), str(label))
        if not isinstance(records, list):
            continue
        rows += [
            row for record in records if isinstance(record, dict) and (row := _pull_row(record, repository, login))
        ]
    return rows


def _list_my_pulls_in(repository: str, login: str, limit: int) -> list[dict[str, Any]] | None:
    """One repository's open pull requests by *login*, via ghx.

    ``ghx pr list`` serves from the repository's cache while it is fresh and
    fetches from GitHub when it is not, and ``--author`` keeps the read to the
    login's own pull requests. None when ghx could not run the read.
    """
    raw = shell._run_cli(_my_pulls_argv([repository], login, limit), timeout=120)
    if not raw:
        return None
    try:
        records = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(records, list):
        return None
    return [row for record in records if isinstance(record, dict) and (row := _pull_row(record, repository, login))]


# --- A pull request's individual checks -------------------------------------
#
# The cached row carries only the head commit's rollup state and the number of
# checks. Which check failed is behind the page's CI badge, so that read
# happens when the badge's popover opens rather than on every page load.

#: A finished check with one of these conclusions passed. GitHub treats neutral
#: and skipped runs as non-blocking, so they read as success here too.
_CHECK_SUCCESS_STATES = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
#: A finished check with one of these conclusions failed.
_CHECK_FAILURE_STATES = frozenset({"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"})
#: The order the checks popover lists: what needs the author first.
_CHECK_STATE_ORDER = {"failure": 0, "pending": 1, "success": 2}
#: What a check that names no state of its own says.
_CHECK_STATE_LABELS = {"failure": "failed", "pending": "running", "success": "passed"}


def _check_state(check: dict[str, Any]) -> str:
    """One ghx check as failure / pending / success."""
    if str(check.get("type") or "") == "StatusContext":
        state = str(check.get("state") or "").upper()
    else:
        # A check run that has not finished carries no conclusion to read.
        if str(check.get("status") or "").upper() not in ("", "COMPLETED"):
            return "pending"
        state = str(check.get("conclusion") or "").upper()
    if state in _CHECK_SUCCESS_STATES:
        return "success"
    if state in _CHECK_FAILURE_STATES:
        return "failure"
    return "pending"


def _check_row(check: dict[str, Any]) -> dict[str, Any] | None:
    """One ghx check as the popover's row, or None when it is unnamed."""
    name = str(check.get("name") or "")
    if not name:
        return None
    state = _check_state(check)
    return {
        "name": name,
        "state": state,
        "url": str(check.get("url") or ""),
        "description": str(check.get("description") or "") or _CHECK_STATE_LABELS[state],
    }


def fetch_pull_checks(owner: str, repo: str, number: int) -> dict[str, Any] | None:
    """One pull request's head-commit checks, failing first.

    Returns ``{"rollup", "checks", "total"}``, or None when ghx could not read
    them. ghx lists the first hundred checks and keeps ``total`` exact, so the
    caller can say what it left out.
    """
    raw = shell._run_cli(
        ["ghx", "pr", "checks", str(number), "--repo", f"{owner}/{repo}", "--json"],
        timeout=60,
    )
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    entries = data.get("checks") or []
    if not isinstance(entries, list):
        return None
    checks = [row for entry in entries if isinstance(entry, dict) and (row := _check_row(entry)) is not None]
    checks.sort(key=lambda check: _CHECK_STATE_ORDER[check["state"]])
    return {
        "rollup": _CI_STATES.get(str(data.get("state") or "").upper(), "none"),
        "checks": checks,
        "total": int(data.get("total") or len(checks)),
    }


def fetch_github_cycle_time(
    owner: str,
    repo: str,
    since: datetime,
    *,
    refresh: bool = False,
) -> dict[str, list[dict[str, Any]]] | None:
    """A repository's closed issues and merged pull requests since ``since``.

    Returns ``{"issues": [...], "pulls": [...]}`` with ISO timestamps, or None
    when GitHub could not be read. Results are cached for
    ``CYCLE_TIME_CACHE_SECONDS`` per repository and window start.
    """
    key = (owner.lower(), repo.lower(), since.date().isoformat())
    cached = _CYCLE_TIME_CACHE.get(key)
    if cached is not None and not refresh:
        fetched_at, data = cached
        if datetime.now(UTC) - fetched_at < timedelta(seconds=CYCLE_TIME_CACHE_SECONDS):
            return data

    since_iso = since.astimezone(UTC).isoformat().replace("+00:00", "Z")
    raw_issues = _paginate_connection(
        _ISSUES_QUERY,
        {"owner": owner, "repo": repo, "since": since_iso},
        lambda payload: payload["data"]["repository"]["issues"],
    )
    if raw_issues is None:
        return None
    issues = [
        {
            "number": issue.get("number"),
            "created_at": issue.get("createdAt"),
            "closed_at": issue.get("closedAt"),
        }
        for issue in raw_issues
        if issue.get("closedAt")
    ]

    raw_pulls = _paginate_connection(
        _PULLS_QUERY,
        {"owner": owner, "repo": repo},
        lambda payload: payload["data"]["repository"]["pullRequests"],
        # Pull requests arrive newest-updated first, and a PR merged in the
        # window was updated in the window too, so a page entirely older than
        # the window ends the walk. A missing timestamp keeps the walk going.
        stop=lambda nodes: all(node.get("updatedAt") and node["updatedAt"] < since_iso for node in nodes),
    )
    if raw_pulls is None:
        return None
    pulls = []
    for pull in raw_pulls:
        if not pull.get("mergedAt"):
            continue
        reviews = [
            {
                "author": (review.get("author") or {}).get("login"),
                "state": review.get("state"),
                "submitted_at": review.get("submittedAt"),
            }
            for review in (pull.get("reviews") or {}).get("nodes") or []
            if review.get("submittedAt")
        ]
        requests = [
            {
                "reviewer": (event.get("requestedReviewer") or {}).get("login"),
                "requested_at": event.get("createdAt"),
            }
            for event in (pull.get("timelineItems") or {}).get("nodes") or []
            if event.get("createdAt")
        ]
        pulls.append(
            {
                "number": pull.get("number"),
                "created_at": pull.get("createdAt"),
                "merged_at": pull.get("mergedAt"),
                "reviews": reviews,
                "review_requests": requests,
            }
        )

    data = {"issues": issues, "pulls": pulls}
    _CYCLE_TIME_CACHE[key] = (datetime.now(UTC), data)
    return data


def _fetch_github(url: str, result: dict[str, Any]) -> None:
    parsed = parse_issue_url(url)
    if not parsed or parsed["provider"] != "github":
        return
    issue = fetch_github_issue(parsed["owner"], parsed["repo"], parsed["number"], parsed["kind"], host=parsed["host"])
    if issue is None:
        if not shell._cli_available("ghx"):
            result["error"] = "ghx is not installed; install it to fetch GitHub issues and pull requests"
        else:
            result["error"] = "ghx could not fetch the GitHub issue or pull request"
        return
    result["title"] = issue["title"] or result["title"]
    result["metadata"] = {
        **parsed,
        "state": issue["state"],
        "number": issue["number"],
        "is_draft": issue.get("is_draft", False),
        "merged_at": issue.get("merged_at"),
        "created_at": issue.get("created_at"),
        "author": issue.get("author"),
    }
    result["content"] = issue["body"]
    result["people"] = issue.get("people") or []
