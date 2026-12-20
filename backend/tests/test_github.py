import json
import subprocess

from _task_helpers import create_task
from fastapi.testclient import TestClient

from agentic.main import app
from agentic.models.items import SourceItem
from agentic.services import github, shell


def test_github_owner_repo():
    assert github.github_owner_repo("https://github.com/psf/requests/issues/1") == ("psf", "requests")
    assert github.github_owner_repo("https://github.com/psf/requests") == ("psf", "requests")
    assert github.github_owner_repo("git@github.com:psf/requests.git") == ("psf", "requests")
    assert github.github_owner_repo("https://gitlab.com/x/y") is None
    assert github.github_owner_repo(None) is None


def test_detect_github_login_reads_gh_config(monkeypatch):
    """The login comes from gh's local config, which costs no API call."""
    seen = []
    monkeypatch.setattr(github, "_cached_github_login", None)

    def fake(cmd: list[str], timeout: int = 60) -> str:
        seen.append(cmd)
        return "tomzx\n"

    monkeypatch.setattr(shell, "_run_cli", fake)
    assert github.detect_github_login() == "tomzx"
    assert seen == [["gh", "config", "get", "-h", "github.com", "user"]]

    # The result is cached for the process, so a second call reads no config.
    assert github.detect_github_login() == "tomzx"
    assert len(seen) == 1
    monkeypatch.setattr(github, "_cached_github_login", None)


def test_list_github_issues_parses(monkeypatch):
    payload = json.dumps(
        [
            {
                "number": 1,
                "title": "T",
                "url": "https://github.com/o/r/issues/1",
                "state": "OPEN",
                "author": {"login": "tom"},
                "labels": [{"name": "bug"}],
                "body": "B",
            }
        ]
    )
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: payload)
    issues = github.list_github_issues("o", "r")
    assert issues is not None
    assert issues[0]["number"] == 1
    assert issues[0]["author"] == "tom"
    assert issues[0]["labels"] == ["bug"]


def test_issues_endpoint(monkeypatch):
    payload = json.dumps([{"number": 5, "title": "Bug", "url": "http://x", "author": {"login": "a"}, "body": ""}])
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: payload)
    with TestClient(app) as client:
        assert client.get("/api/github/issues", params={"owner": "o", "repo": "r"}).json()[0]["number"] == 5
        # needs a repository or owner/repo
        assert client.get("/api/github/issues").status_code == 400


def test_fetch_github_issue(monkeypatch):
    payload = json.dumps(
        {
            "number": 7,
            "title": "Bug",
            "url": "https://github.com/o/r/issues/7",
            "state": "OPEN",
            "author": {"login": "a"},
            "labels": [{"name": "bug"}],
            "body": "body",
        }
    )
    seen: dict = {}

    def fake(cmd, timeout=60):
        seen["cmd"] = cmd
        return payload

    monkeypatch.setattr(shell, "_run_cli", fake)
    issue = github.fetch_github_issue("o", "r", 7)
    assert issue is not None
    assert issue["title"] == "Bug"
    assert issue["labels"] == ["bug"]
    assert seen["cmd"][0] == "ghx" and seen["cmd"][1] == "issue"

    github.fetch_github_issue("o", "r", 7, kind="pull_request")
    assert seen["cmd"][1] == "pr"


def test_fetch_github_pull_request_carries_draft_and_state(monkeypatch):
    payload = json.dumps(
        {
            "number": 7,
            "title": "Draft PR",
            "url": "https://github.com/o/r/pull/7",
            "state": "MERGED",
            "isDraft": False,
            "mergedAt": "2026-10-11T05:23:53Z",
            "reviewDecision": "APPROVED",
            "author": {"login": "a"},
            "labels": [],
            "body": "wip",
        }
    )
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: payload)

    issue = github.fetch_github_issue("o", "r", 7, kind="pull_request")
    assert issue is not None
    assert issue["state"] == "MERGED"
    assert issue["is_draft"] is False
    assert issue["merged_at"] == "2026-10-11T05:23:53Z"
    assert issue["review_decision"] == "APPROVED"

    # The fetched metadata carries the state, draft flag, merge time, and author
    # through to the item.
    result = {"metadata": {}, "content": "", "title": "", "people": []}
    github._fetch_github("https://github.com/o/r/pull/7", result)
    assert result["metadata"]["kind"] == "pull_request"
    assert result["metadata"]["state"] == "MERGED"
    assert result["metadata"]["is_draft"] is False
    assert result["metadata"]["merged_at"] == "2026-10-11T05:23:53Z"
    assert result["metadata"]["author"] == "a"


def test_list_github_pulls_parses(monkeypatch):
    payload = json.dumps(
        [
            {
                "number": 6,
                "title": "Bump vite",
                "url": "https://github.com/o/r/pull/6",
                "state": "CLOSED",
                "isDraft": False,
                "mergedAt": None,
                "createdAt": "2026-10-11T03:53:08Z",
                "author": {"login": "dependabot"},
                "labels": [{"name": "dependencies"}],
            }
        ]
    )
    seen: dict = {}

    def fake(cmd, timeout=60):
        seen["cmd"] = cmd
        return payload

    monkeypatch.setattr(shell, "_run_cli", fake)
    pulls = github.list_github_pulls("o", "r", state="all")
    assert pulls is not None
    assert pulls[0]["kind"] == "pr"
    assert pulls[0]["state"] == "CLOSED"
    assert pulls[0]["author"] == "dependabot"
    assert seen["cmd"][1] == "pr"
    # The listing asks ghx for just the fields it renders, not the whole object.
    assert "--json" in seen["cmd"] and "isDraft" in seen["cmd"][seen["cmd"].index("--json") + 1]


def test_list_github_pulls_returns_none_when_cli_fails(monkeypatch):
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
    assert github.list_github_pulls("o", "r") is None


def test_list_github_repo_items_combines_issues_and_pulls(monkeypatch):
    issue = json.dumps([{"number": 1, "title": "Bug", "url": "http://i/1", "state": "OPEN", "body": "long"}])
    pull = json.dumps([{"number": 2, "title": "Fix", "url": "http://p/2", "state": "MERGED", "isDraft": False}])

    def fake(cmd, timeout=60):
        return issue if cmd[1] == "issue" else pull

    monkeypatch.setattr(shell, "_run_cli", fake)
    listing = github.list_github_repo_items("o", "r")
    assert listing is not None
    assert listing["failed"] == []
    assert [item["kind"] for item in listing["items"]] == ["issue", "pr"]
    # The issue's body is dropped: the listing only needs metadata.
    assert "body" not in listing["items"][0]


def test_list_github_repo_items_returns_none_when_both_fail(monkeypatch):
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
    assert github.list_github_repo_items("o", "r") is None


def test_list_github_repo_items_reports_a_one_kind_failure(monkeypatch):
    pull = json.dumps([{"number": 2, "title": "Fix", "url": "http://p/2", "state": "OPEN", "isDraft": False}])

    def fake(cmd, timeout=60):
        return None if cmd[1] == "issue" else pull

    monkeypatch.setattr(shell, "_run_cli", fake)
    listing = github.list_github_repo_items("o", "r")
    assert listing is not None
    assert listing["failed"] == ["issues"]
    assert [item["kind"] for item in listing["items"]] == ["pr"]


def test_refresh_github_cache(monkeypatch):
    seen: dict = {}

    def fake(cmd, timeout=60):
        seen["cmd"] = cmd
        return "cached"

    monkeypatch.setattr(shell, "_run_cli", fake)
    assert github.refresh_github_cache("o", "r") is True
    assert seen["cmd"][:2] == ["ghx", "cache"]
    # A refresh is a delta fetch, never a forced full re-download.
    assert "--force" not in seen["cmd"]
    assert "--type" not in seen["cmd"]

    assert github.refresh_github_cache("o", "r", types="prs") is True
    assert seen["cmd"][-2:] == ["--type", "prs"]

    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
    assert github.refresh_github_cache("o", "r") is False


def test_list_cached_repositories_reads_completed_caches(monkeypatch):
    seen: dict = {}
    rows = [
        {"nameWithOwner": "o/warm", "cachedAt": "2026-10-20T00:00:00Z"},
        # A record with no completed run carries the zero instant.
        {"nameWithOwner": "o/partial", "cachedAt": "0001-01-01T00:00:00Z"},
        # Items written by list and view reads alone carry no cache metadata.
        {"nameWithOwner": "o/read-through", "cachedAt": None},
    ]

    def fake(cmd, timeout=60):
        seen["cmd"] = cmd
        seen["timeout"] = timeout
        return json.dumps(rows)

    monkeypatch.setattr(shell, "_run_cli", fake)

    assert github.list_cached_repositories() == {"o/warm"}
    assert seen["cmd"] == ["ghx", "repo", "list", "--json", "nameWithOwner,cachedAt"]
    assert seen["timeout"] == 30


def test_list_cached_repositories_reports_an_unreadable_cache(monkeypatch):
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
    assert github.list_cached_repositories() is None

    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: "not json")
    assert github.list_cached_repositories() is None

    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: json.dumps({"repos": []}))
    assert github.list_cached_repositories() is None


def test_repository_endpoint(monkeypatch):
    issue = json.dumps([{"number": 1, "title": "Bug", "url": "http://i/1", "state": "OPEN", "body": "b"}])
    pull = json.dumps([{"number": 2, "title": "Fix", "url": "http://p/2", "state": "MERGED", "isDraft": False}])
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: issue if cmd[1] == "issue" else pull)
    with TestClient(app) as client:
        body = client.get("/api/github/repository", params={"owner": "o", "repo": "r"}).json()
        assert [(row["kind"], row["number"]) for row in body["items"]] == [("issue", 1), ("pr", 2)]
        assert body["failed"] == []
        # needs a repository or owner/repo
        assert client.get("/api/github/repository").status_code == 400

        monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
        assert client.get("/api/github/repository", params={"owner": "o", "repo": "r"}).status_code == 502


def test_repository_endpoint_never_runs_ghx_cache(monkeypatch):
    """The listing only reads ghx's cache; the background job refreshes it."""
    seen: list[list[str]] = []

    def fake(cmd, timeout=60):
        seen.append(cmd)
        return "[]"

    monkeypatch.setattr(shell, "_run_cli", fake)
    with TestClient(app) as client:
        # A stray refresh flag from an older client is ignored, not honoured.
        client.get("/api/github/repository", params={"owner": "o", "repo": "r", "refresh": "true"})
    assert seen
    assert not [cmd for cmd in seen if cmd[:2] == ["ghx", "cache"]]


def test_repository_endpoint_syncs_the_items_it_names(monkeypatch):
    """The repository listing writes its state back onto the stored items."""
    issue = json.dumps(
        [
            {
                "number": 1,
                "title": "Bug",
                "url": "https://github.com/o/r/issues/1",
                "state": "CLOSED",
                "author": {"login": "alice"},
                "body": "b",
            }
        ]
    )
    pull = json.dumps(
        [
            {
                "number": 2,
                "title": "Fix",
                "url": "https://github.com/o/r/pull/2",
                "state": "MERGED",
                "isDraft": False,
                "mergedAt": "2026-10-11T05:23:53Z",
                "author": {"login": "bob"},
            }
        ]
    )
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: issue if cmd[1] == "issue" else pull)
    with TestClient(app) as client:
        item = client.post(
            "/api/items", json={"url": "https://github.com/o/r/issues/1", "title": "Bug", "fetch": False}
        ).json()
        assert item["metadata_json"].get("state") is None

        client.get("/api/github/repository", params={"owner": "o", "repo": "r"})
        refreshed = client.get(f"/api/items/{item['id']}").json()
        assert refreshed["metadata_json"]["state"] == "CLOSED"
        assert refreshed["metadata_json"]["author"] == "alice"

        # A second, identical listing has no drift to write, so the item stands.
        updated_at = refreshed["updated_at"]
        client.get("/api/github/repository", params={"owner": "o", "repo": "r"})
        assert client.get(f"/api/items/{item['id']}").json()["updated_at"] == updated_at
        client.delete(f"/api/items/{item['id']}")


def test_repository_endpoint_leaves_other_repositories_items_alone(monkeypatch):
    """A listing touches only the items of the repository it lists."""
    pull = json.dumps(
        [
            {
                "number": 2,
                "title": "Fix",
                "url": "https://github.com/o/r/pull/2",
                "state": "OPEN",
                "isDraft": True,
                "mergedAt": None,
                "author": {"login": "bob"},
            }
        ]
    )
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: "[]" if cmd[1] == "issue" else pull)
    with TestClient(app) as client:
        other = client.post(
            "/api/items", json={"url": "https://github.com/x/y/issues/1", "title": "Elsewhere", "fetch": False}
        ).json()

        client.get("/api/github/repository", params={"owner": "o", "repo": "r"})

        after = client.get(f"/api/items/{other['id']}").json()
        assert after["metadata_json"] == {}
        assert after["updated_at"] == other["updated_at"]
        client.delete(f"/api/items/{other['id']}")


def test_issue_endpoint(monkeypatch):
    payload = json.dumps({"number": 9, "title": "Single", "url": "http://x", "author": {"login": "a"}, "body": "b"})
    monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: payload)
    with TestClient(app) as client:
        issue = client.get("/api/github/issue", params={"url": "https://github.com/o/r/issues/9"})
        assert issue.status_code == 200
        assert issue.json()["number"] == 9
        # not a GitHub issue URL
        assert client.get("/api/github/issue", params={"url": "https://example.com/x"}).status_code == 400

        monkeypatch.setattr(shell, "_run_cli", lambda cmd, timeout=60: None)
        assert client.get("/api/github/issue", params={"url": "https://github.com/o/r/issues/9"}).status_code == 502


def test_create_github_issue(monkeypatch):
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="https://github.com/o/r/issues/12\n", stderr="")

    monkeypatch.setattr(shell.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setattr(shell.subprocess, "run", fake_run)

    issue = github.create_github_issue("o", "r", "A title", "A body")
    assert issue is not None
    assert issue["number"] == 12
    assert issue["url"] == "https://github.com/o/r/issues/12"
    assert issue["state"] == "OPEN"
    assert seen["cmd"][:2] == ["gh", "issue"]
    assert "o/r" in seen["cmd"]
    assert "A title" in seen["cmd"]
    assert "A body" in seen["cmd"]


def test_create_github_issue_none_on_failure(monkeypatch):
    monkeypatch.setattr(shell.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setattr(
        shell.subprocess,
        "run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="nope"),
    )
    assert github.create_github_issue("o", "r", "T") is None

    # gh missing altogether.
    monkeypatch.setattr(shell.shutil, "which", lambda name: None)
    assert github.create_github_issue("o", "r", "T") is None


def test_approve_github_pull_request(monkeypatch):
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(shell.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setattr(shell.subprocess, "run", fake_run)

    assert github.approve_github_pull_request("o", "r", 12) is None
    assert seen["cmd"] == ["gh", "pr", "review", "12", "--repo", "o/r", "--approve"]

    # A review comment rides along only when one was given.
    assert github.approve_github_pull_request("o", "r", 12, "Looks good") is None
    assert seen["cmd"] == [
        "gh",
        "pr",
        "review",
        "12",
        "--repo",
        "o/r",
        "--approve",
        "--body",
        "Looks good",
    ]


def test_approve_github_pull_request_reports_the_failure(monkeypatch):
    monkeypatch.setattr(shell.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setattr(
        shell.subprocess,
        "run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(
            cmd, 1, stdout="", stderr="Can not approve your own pull request\n"
        ),
    )
    assert github.approve_github_pull_request("o", "r", 12) == "Can not approve your own pull request"

    # gh missing altogether.
    monkeypatch.setattr(shell.shutil, "which", lambda name: None)
    assert github.approve_github_pull_request("o", "r", 12) == "gh is not installed"


def test_comment_github_pull_request(monkeypatch):
    seen: dict = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(shell.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(shell.subprocess, "run", fake_run)

    assert github.comment_github_pull_request("o", "r", 12, "Looks good") is None
    assert seen["cmd"] == ["ghx", "pr", "comment", "12", "--repo", "o/r", "--body", "Looks good"]


def test_comment_github_pull_request_reports_the_failure(monkeypatch):
    monkeypatch.setattr(shell.shutil, "which", lambda name: "/usr/bin/ghx")
    monkeypatch.setattr(
        shell.subprocess,
        "run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not authenticated\n"),
    )
    assert github.comment_github_pull_request("o", "r", 12, "Looks good") == "not authenticated"

    # ghx missing altogether.
    monkeypatch.setattr(shell.shutil, "which", lambda name: None)
    assert github.comment_github_pull_request("o", "r", 12, "Looks good") == "ghx is not installed"


def test_comment_pull_request_endpoint(monkeypatch):
    from agentic.routers import github as github_router

    seen: dict = {}

    def fake_comment(owner, repo, number, body):
        seen.update(owner=owner, repo=repo, number=number, body=body)
        return None

    monkeypatch.setattr(github_router, "comment_github_pull_request", fake_comment)
    with TestClient(app) as client:
        res = client.post(
            "/api/github/pull/comment",
            json={"url": "https://github.com/o/r/pull/12", "body": "  Looks good  "},
        )
        assert res.status_code == 200
        assert res.json() == {"url": "https://github.com/o/r/pull/12", "commented": True}
        # The body is trimmed before it reaches the CLI.
        assert seen == {"owner": "o", "repo": "r", "number": "12", "body": "Looks good"}

        empty = client.post("/api/github/pull/comment", json={"url": "https://github.com/o/r/pull/12", "body": " "})
        assert empty.status_code == 400

        # Not a pull request URL.
        assert (
            client.post(
                "/api/github/pull/comment",
                json={"url": "https://github.com/o/r/issues/12", "body": "hi"},
            ).status_code
            == 400
        )

        monkeypatch.setattr(
            github_router, "comment_github_pull_request", lambda *args, **kwargs: "ghx is not installed"
        )
        failed = client.post(
            "/api/github/pull/comment",
            json={"url": "https://github.com/o/r/pull/12", "body": "hi"},
        )
        assert failed.status_code == 502
        assert "ghx is not installed" in failed.json()["detail"]


def test_create_issue_endpoint(monkeypatch):
    from agentic.routers import github as github_router

    created: dict = {}

    def fake_create(owner, repo, title, body=""):
        created.update(owner=owner, repo=repo, title=title, body=body)
        return {
            "number": 4,
            "title": title,
            "url": "https://github.com/o/r/issues/4",
            "state": "OPEN",
            "body": body,
        }

    monkeypatch.setattr(github_router, "create_github_issue", fake_create)
    with TestClient(app) as client:
        res = client.post("/api/github/issues", json={"owner": "o", "repo": "r", "title": "T", "body": "B"})
        assert res.status_code == 200
        assert res.json()["number"] == 4
        assert created == {"owner": "o", "repo": "r", "title": "T", "body": "B"}

        # A title is required, and a repository must resolve to owner/repo.
        assert client.post("/api/github/issues", json={"owner": "o", "repo": "r", "title": "   "}).status_code == 400
        assert client.post("/api/github/issues", json={"title": "T"}).status_code == 400

        # A failed `gh` call reads as a bad gateway, not a crash.
        monkeypatch.setattr(github_router, "create_github_issue", lambda *args, **kwargs: None)
        assert client.post("/api/github/issues", json={"owner": "o", "repo": "r", "title": "T"}).status_code == 502


def test_task_links_endpoint_reads_each_linked_item_state(monkeypatch):
    issue = json.dumps(
        {
            "number": 1,
            "title": "An issue",
            "url": "https://github.com/o/r/issues/1",
            "state": "OPEN",
            "author": {"login": "alice"},
        }
    )
    pull = json.dumps(
        {
            "number": 2,
            "title": "A pull request",
            "url": "https://github.com/o/r/pull/2",
            "state": "OPEN",
            "isDraft": False,
            "author": {"login": "alice"},
            "baseRefName": "main",
            "headRefName": "agentic/the-thing-1234",
            "reviewDecision": "APPROVED",
            "reviews": [{"author": {"login": "bob"}, "state": "APPROVED"}],
            "reviewRequests": [{"type": "User", "login": "carol"}, {"type": "Team", "name": "platform"}],
            "checks": {"state": "SUCCESS", "total": 1},
            "reviewThreads": {"total": 2, "open": 1},
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "body": "Closes the thing",
            "createdAt": "2026-10-01T00:00:00Z",
            "lastEditedAt": "2026-10-02T00:00:00Z",
            "headCommittedAt": "2026-10-01T12:00:00Z",
            "closingIssuesReferences": [
                {"number": 7, "title": "The bug", "state": "OPEN", "url": "https://github.com/o/r/issues/7"}
            ],
        }
    )

    def fake(cmd, timeout=60):
        if cmd[:2] == ["ghx", "issue"]:
            return issue
        if cmd[:2] == ["ghx", "pr"]:
            return pull
        return None

    monkeypatch.setattr(shell, "_run_cli", fake)
    with TestClient(app) as client:
        task = create_task(client, {"title": "Linked work"}).json()
        issue_item = client.post(
            "/api/items", json={"url": "https://github.com/o/r/issues/1", "title": "An issue", "fetch": False}
        ).json()
        pull_item = client.post(
            "/api/items", json={"url": "https://github.com/o/r/pull/2", "title": "A pull request", "fetch": False}
        ).json()
        client.post(f"/api/tasks/{task['id']}/items", json={"item_id": issue_item["id"]})
        client.post(f"/api/tasks/{task['id']}/items", json={"item_id": pull_item["id"]})

        links = client.get(f"/api/github/task/{task['id']}").json()

        assert links["issues"] == [
            {"number": 1, "title": "An issue", "url": "https://github.com/o/r/issues/1", "state": "OPEN"}
        ]
        row = links["pulls"][0]
        assert row["number"] == 2
        assert row["state"] == "OPEN"
        # The branches let the list tell a stacked pull request from one based on
        # the trunk.
        assert row["base_branch"] == "main"
        assert row["head_branch"] == "agentic/the-thing-1234"
        assert row["requested_users"] == ["carol"]
        assert row["requested_teams"] == ["platform"]
        assert row["mergeable"] is True
        assert row["merge_state"] == "CLEAN"
        assert row["ready_to_merge"] is True
        assert row["open_threads"] == 1
        assert row["linked_issues"] == [7]
        assert row["has_description"] is True
        assert row["description_updated"] is True

        client.delete(f"/api/tasks/{task['id']}")
        client.delete(f"/api/items/{issue_item['id']}")
        client.delete(f"/api/items/{pull_item['id']}")


def test_create_task_from_github(monkeypatch):
    # Stub the item fetch so no network/gh is needed.
    from agentic.routers import task_writes as tasks_router

    def fake_upsert(session, payload):
        item = SourceItem(source="github", kind="issue", url=payload.url, title="Imported issue", content="body text")
        session.add(item)
        session.commit()
        session.refresh(item)
        return item

    monkeypatch.setattr(tasks_router, "_upsert_item", fake_upsert)
    with TestClient(app) as client:
        task = create_task(client, {"github_url": "https://github.com/o/r/issues/9"}).json()
        assert task["title"] == "Imported issue"
        assert task["description"] == "body text"

        detail = client.get(f"/api/tasks/{task['id']}").json()
        assert len(detail["associations"]) == 1
        assert detail["associations"][0]["item"]["url"] == "https://github.com/o/r/issues/9"
        assert any(e["type"] == "item_added" for e in detail["timeline"])
        # Delete the task and the item it imported: the item is keyed by its URL,
        # so a test that leaves it behind makes the same URL resolve to it later
        # (a store row with content is not fetched again).
        client.delete(f"/api/tasks/{task['id']}")
        client.delete(f"/api/items/{detail['associations'][0]['item']['id']}")
