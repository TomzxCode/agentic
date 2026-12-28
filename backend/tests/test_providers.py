"""Issue/PR provider parsing, adapters, and endpoints."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from agentic.config import settings
from agentic.db import engine
from agentic.main import app
from agentic.models.system import Setting
from agentic.services import shell, sources
from agentic.services.providers import azure_devops, bitbucket, gitea, gitlab, jira, linear, registry
from agentic.services.providers.base import ProviderUnsupported, RemoteRef
from agentic.services.providers.gitea import GiteaProvider
from agentic.services.providers.gitlab import GitLabProvider


def _resolved(url: str):
    resolved = registry.provider_for_url(url)
    assert resolved is not None
    return resolved


def test_provider_url_and_remote_parsing(monkeypatch):
    monkeypatch.setattr(settings, "gitea_hosts", "gitea.com,git.example.com")

    gitlab_issue = registry.provider_for_url("https://gitlab.com/group/proj/-/issues/12")
    assert gitlab_issue is not None
    provider, ref = gitlab_issue
    assert provider.name == "gitlab"
    assert (ref.owner, ref.repo, ref.kind, ref.number) == ("group", "proj", "issue", "12")
    assert ref.external_id == "gitlab.com/group/proj#12"

    nested = registry.provider_for_url("https://gitlab.com/group/sub/proj/-/merge_requests/4")
    assert nested is not None
    assert nested[1].owner == "group/sub"
    assert nested[1].repo == "proj"
    assert nested[1].kind == "pull_request"

    gitea = registry.provider_for_url("https://git.example.com/o/r/pulls/7")
    assert gitea is not None
    assert gitea[0].name == "gitea"
    assert gitea[1].kind == "pull_request"

    linear = registry.provider_for_url("https://linear.app/acme/issue/ENG-123/fix-the-parser")
    assert linear is not None
    assert linear[0].name == "linear"
    assert linear[1].owner == "acme"
    assert linear[1].repo == ""
    assert linear[1].number == "ENG-123"
    assert linear[1].kind == "issue"

    assert registry.provider_for_url("https://example.com/o/r/issues/1") is None

    github_remote = registry.parse_remote_url("git@github.com:o/r.git")
    assert github_remote is not None and github_remote.provider == "github"
    assert (github_remote.owner, github_remote.repo) == ("o", "r")

    gitlab_remote = registry.parse_remote_url("git@gitlab.com:group/sub/proj.git")
    assert gitlab_remote is not None and gitlab_remote.provider == "gitlab"
    assert (gitlab_remote.owner, gitlab_remote.repo) == ("group/sub", "proj")

    gitea_remote = registry.parse_remote_url("https://git.example.com/o/r.git")
    assert gitea_remote is not None and gitea_remote.provider == "gitea"
    assert registry.parse_remote_url("https://example.com/o/r.git") is None


def test_more_provider_urls_and_remotes(monkeypatch):
    monkeypatch.setattr(settings, "github_hosts", "github.com,ghe.example.com")
    monkeypatch.setattr(settings, "gitea_hosts", "gitea.com,codeberg.org")
    monkeypatch.setattr(settings, "bitbucket_hosts", "bitbucket.org,bitbucket.example.com")
    monkeypatch.setattr(settings, "azure_devops_hosts", "dev.azure.com")
    monkeypatch.setattr(settings, "jira_hosts", "jira.example.com")

    ghe_provider, ghe_ref = _resolved("https://ghe.example.com/o/r/issues/5")
    assert ghe_provider.name == "github"
    assert ghe_ref.host == "ghe.example.com" and ghe_ref.external_id == "ghe.example.com/o/r#5"
    ghe_remote = registry.parse_remote_url("git@ghe.example.com:o/r.git")
    assert ghe_remote is not None and (ghe_remote.provider, ghe_remote.host) == ("github", "ghe.example.com")

    codeberg_provider, codeberg_ref = _resolved("https://codeberg.org/o/r/pulls/3")
    assert codeberg_provider.name == "gitea"
    assert codeberg_ref.kind == "pull_request" and codeberg_ref.host == "codeberg.org"
    codeberg_remote = registry.parse_remote_url("https://codeberg.org/o/r.git")
    assert codeberg_remote is not None and codeberg_remote.provider == "gitea"

    bb_provider, bb_ref = _resolved("https://bitbucket.org/ws/repo/pull-requests/12")
    assert bb_provider.name == "bitbucket"
    assert (bb_ref.owner, bb_ref.repo, bb_ref.kind) == ("ws", "repo", "pull_request")
    bb_issue_provider, bb_issue_ref = _resolved("https://bitbucket.org/ws/repo/issues/4")
    assert bb_issue_provider.name == "bitbucket" and bb_issue_ref.kind == "issue"
    bb_dc_provider, bb_dc_ref = _resolved(
        "https://bitbucket.example.com/projects/PROJ/repos/repo/pull-requests/9/overview"
    )
    assert bb_dc_provider.name == "bitbucket"
    assert (bb_dc_ref.owner, bb_dc_ref.repo, bb_dc_ref.kind, bb_dc_ref.number) == (
        "PROJ",
        "repo",
        "pull_request",
        "9",
    )
    bb_cloud_remote = registry.parse_remote_url("git@bitbucket.org:ws/repo.git")
    assert bb_cloud_remote is not None and bb_cloud_remote.provider == "bitbucket"
    bb_dc_remote = registry.parse_remote_url("https://bitbucket.example.com/scm/PROJ/repo.git")
    assert bb_dc_remote is not None and (bb_dc_remote.owner, bb_dc_remote.repo) == ("PROJ", "repo")

    az_provider, az_ref = _resolved("https://dev.azure.com/acme/Platform/_git/api/pullrequest/7")
    assert az_provider.name == "azure_devops"
    assert (az_ref.host, az_ref.owner, az_ref.repo, az_ref.kind) == (
        "dev.azure.com",
        "acme/Platform",
        "api",
        "pull_request",
    )
    az_issue_provider, az_issue_ref = _resolved("https://dev.azure.com/acme/Platform/_workitems/edit/42")
    assert az_issue_provider.name == "azure_devops"
    assert (az_issue_ref.owner, az_issue_ref.repo, az_issue_ref.kind, az_issue_ref.number) == (
        "acme/Platform",
        "",
        "issue",
        "42",
    )
    visual_ref = _resolved("https://acme.visualstudio.com/Platform/_git/api/pullrequest/8")[1]
    assert (visual_ref.host, visual_ref.owner, visual_ref.repo) == ("dev.azure.com", "acme/Platform", "api")
    for remote_url in (
        "https://dev.azure.com/acme/Platform/_git/api",
        "https://acme.visualstudio.com/Platform/_git/api",
        "git@ssh.dev.azure.com:v3/acme/Platform/api",
    ):
        az_remote = registry.parse_remote_url(remote_url)
        assert az_remote is not None
        assert (az_remote.provider, az_remote.host, az_remote.owner, az_remote.repo) == (
            "azure_devops",
            "dev.azure.com",
            "acme/Platform",
            "api",
        )

    jira_provider, jira_ref = _resolved("https://acme.atlassian.net/browse/ENG-42")
    assert jira_provider.name == "jira"
    assert (jira_ref.host, jira_ref.owner, jira_ref.repo, jira_ref.kind, jira_ref.number) == (
        "acme.atlassian.net",
        "acme",
        "",
        "issue",
        "ENG-42",
    )
    dc_jira_provider, dc_jira_ref = _resolved("https://jira.example.com/browse/OPS-7")
    assert dc_jira_provider.name == "jira" and dc_jira_ref.owner == ""


def test_bitbucket_cloud_and_datacenter_adapters(monkeypatch):
    monkeypatch.setattr(settings, "bitbucket_hosts", "bitbucket.org,bitbucket.example.com")
    calls = []

    def fake(method, url, *, headers=None, params=None, json=None, timeout=20):
        calls.append((method, url, headers, params, json))
        if url.endswith("/repositories/ws/repo/pullrequests/5"):
            return {
                "id": 5,
                "title": "Fix",
                "description": "Body",
                "state": "OPEN",
                "draft": True,
                "author": {"display_name": "Alice"},
                "created_on": "2026-01-01T00:00:00Z",
                "updated_on": "2026-01-02T00:00:00Z",
                "links": {"html": {"href": "https://bitbucket.org/ws/repo/pull-requests/5"}},
                "source": {"branch": {"name": "feature"}, "commit": {"hash": "abc"}},
                "destination": {"branch": {"name": "main"}},
                "reviewers": [{"display_name": "Bob"}],
            }
        if url.endswith("/repositories/ws/repo/issues/3"):
            return {
                "id": 3,
                "title": "Issue",
                "content": {"raw": "Issue body"},
                "state": "new",
                "reporter": {"display_name": "Alice"},
                "created_on": "2026-01-01T00:00:00Z",
                "updated_on": "2026-01-02T00:00:00Z",
            }
        if method == "GET" and url.endswith("/repositories/ws/repo/pullrequests"):
            return {"values": [{"id": 5, "title": "Fix", "state": "OPEN"}], "next": None}
        if method == "GET" and url.endswith("/repositories/ws/repo/issues"):
            return {"values": [{"id": 3, "title": "Issue", "state": "new"}], "next": None}
        if method == "POST" and url.endswith("/repositories/ws/repo/issues"):
            return {"id": 9, "title": "New", "content": {"raw": "Text"}, "state": "new"}
        if method == "POST" and url.endswith("/pullrequests/5/comments"):
            return {"id": 1}
        if url.endswith("/rest/api/1.0/projects/PROJ/repos/repo/pull-requests/9"):
            return {
                "id": 9,
                "title": "DC PR",
                "description": "DC body",
                "state": "MERGED",
                "author": {"user": {"displayName": "Alice"}},
                "createdDate": 1767225600000,
                "updatedDate": 1767312000000,
                "fromRef": {"displayId": "feature", "latestCommit": "deadbeef"},
                "toRef": {"displayId": "main"},
            }
        if method == "POST" and url.endswith("/rest/api/1.0/projects/PROJ/repos/repo/pull-requests/9/comments"):
            return {"id": 2}
        return None

    monkeypatch.setattr(settings, "bitbucket_username", "me@example.com")
    monkeypatch.setattr(settings, "bitbucket_token", "secret")
    monkeypatch.setattr(bitbucket, "request_json", fake)

    provider, ref = _resolved("https://bitbucket.org/ws/repo/pull-requests/5")
    item = provider.fetch_item(ref)
    assert item is not None
    assert item["provider"] == "bitbucket" and item["is_draft"] is True
    assert item["author"] == "Alice" and item["base_branch"] == "main" and item["head_branch"] == "feature"
    assert [person["handle"] for person in item["people"]] == ["Alice", "Bob"]
    assert calls[-1][2]["Authorization"].startswith("Basic ")

    issue_ref = _resolved("https://bitbucket.org/ws/repo/issues/3")[1]
    issue = provider.fetch_item(issue_ref)
    assert issue is not None and issue["state"] == "OPEN" and issue["body"] == "Issue body"

    remote = registry.parse_remote_url("https://bitbucket.org/ws/repo.git")
    assert remote is not None
    pulls = provider.list_pulls(remote, state="open", limit=10)
    assert pulls is not None and pulls[0]["kind"] == "pull_request"
    issues = provider.list_issues(remote, state="open", limit=10)
    assert issues is not None and issues[0]["kind"] == "issue"
    created = provider.create_issue(remote, "New", "Text")
    assert created is not None and created["number"] == 9
    assert provider.comment_pull(ref, "hi") is None

    _, dc_ref = _resolved("https://bitbucket.example.com/projects/PROJ/repos/repo/pull-requests/9/overview")
    dc_item = provider.fetch_item(dc_ref)
    assert dc_item is not None and dc_item["state"] == "MERGED"
    assert dc_item["created_at"].startswith("2026-01-01T00:00:00")
    assert provider.comment_pull(dc_ref, "hi") is None
    dc_remote = registry.parse_remote_url("https://bitbucket.example.com/scm/PROJ/repo.git")
    assert dc_remote is not None
    with pytest.raises(ProviderUnsupported):
        provider.list_issues(dc_remote)
    with pytest.raises(ProviderUnsupported):
        provider.create_issue(dc_remote, "New")


def test_azure_devops_adapter(monkeypatch):
    monkeypatch.setattr(settings, "azure_devops_token", "pat-token")
    calls = []

    def fake(method, url, *, headers=None, params=None, json=None, timeout=20):
        calls.append((method, url, headers, params, json))
        if url.endswith("/_apis/wit/workitems/42?api-version=7.1"):
            return {
                "id": 42,
                "fields": {
                    "System.Title": "Fix the bug",
                    "System.Description": "Details",
                    "System.State": "Closed",
                    "System.CreatedDate": "2026-01-01T00:00:00Z",
                    "System.ChangedDate": "2026-01-02T00:00:00Z",
                    "System.CreatedBy": {"displayName": "Alice"},
                    "System.Tags": "bug; urgent",
                },
                "_links": {"html": {"href": "https://dev.azure.com/acme/Platform/_workitems/edit/42"}},
            }
        if url.endswith("/_apis/git/repositories/api/pullrequests/7?api-version=7.1"):
            return {
                "pullRequestId": 7,
                "title": "PR",
                "description": "PR body",
                "status": "completed",
                "isDraft": False,
                "createdBy": {"displayName": "Alice"},
                "creationDate": "2026-01-01T00:00:00Z",
                "closedDate": "2026-01-02T00:00:00Z",
                "sourceRefName": "refs/heads/feature",
                "targetRefName": "refs/heads/main",
                "lastMergeSourceCommit": {"commitId": "abc123"},
            }
        if url.endswith("/_apis/wit/wiql?api-version=7.1"):
            return {"workItems": [{"id": 42}]}
        if url.endswith("/_apis/wit/workitemsbatch?api-version=7.1"):
            return {
                "value": [
                    {
                        "id": 42,
                        "fields": {
                            "System.Title": "Fix the bug",
                            "System.State": "Closed",
                            "System.CreatedBy": {"displayName": "Alice"},
                        },
                    }
                ]
            }
        if url.endswith("/_apis/git/repositories/api/pullrequests") and method == "GET":
            return {
                "value": [
                    {
                        "pullRequestId": 7,
                        "title": "PR",
                        "status": "active",
                        "sourceRefName": "refs/heads/feature",
                        "targetRefName": "refs/heads/main",
                    }
                ]
            }
        if method == "POST" and url.endswith("/_apis/wit/workitems/$Issue?api-version=7.1"):
            return {"id": 43, "fields": {"System.Title": "New", "System.State": "Active"}}
        if method == "POST" and url.endswith("/threads?api-version=7.1"):
            return {"id": 1}
        return None

    monkeypatch.setattr(azure_devops, "request_json", fake)
    provider, ref = _resolved("https://dev.azure.com/acme/Platform/_workitems/edit/42")
    item = provider.fetch_item(ref)
    assert item is not None
    assert item["provider"] == "azure_devops" and item["state"] == "CLOSED"
    assert item["author"] == "Alice" and item["labels"] == ["bug", "urgent"]
    assert calls[-1][2]["Authorization"].startswith("Basic ")

    _, pr_ref = _resolved("https://dev.azure.com/acme/Platform/_git/api/pullrequest/7")
    pr = provider.fetch_item(pr_ref)
    assert pr is not None
    assert pr["state"] == "MERGED" and pr["base_branch"] == "main" and pr["head_branch"] == "feature"
    assert pr["head_sha"] == "abc123"

    remote = registry.parse_remote_url("https://dev.azure.com/acme/Platform/_git/api")
    assert remote is not None
    issues = provider.list_issues(remote, state="all", limit=10)
    assert issues is not None and issues[0]["number"] == 42
    pulls = provider.list_pulls(remote, state="open", limit=10)
    assert pulls is not None and pulls[0]["number"] == 7
    created = provider.create_issue(remote, "New", "Details")
    assert created is not None and created["number"] == 43
    assert provider.comment_pull(pr_ref, "hi") is None


def test_jira_adapter(monkeypatch):
    monkeypatch.setattr(settings, "jira_email", "me@example.com")
    monkeypatch.setattr(settings, "jira_token", "api-token")
    calls = []

    def fake(method, url, *, headers=None, params=None, json=None, timeout=20):
        calls.append((method, url, headers, params))
        return {
            "key": "ENG-42",
            "fields": {
                "summary": "Fix the parser",
                "description": {
                    "type": "doc",
                    "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Details"}]}],
                },
                "status": {"name": "Done", "statusCategory": {"key": "done"}},
                "created": "2026-01-01T00:00:00Z",
                "updated": "2026-01-02T00:00:00Z",
                "reporter": {"displayName": "Alice"},
                "assignee": {"displayName": "Bob"},
                "labels": ["bug"],
            },
        }

    monkeypatch.setattr(jira, "request_json", fake)
    provider, ref = _resolved("https://acme.atlassian.net/browse/ENG-42")
    item = provider.fetch_item(ref)
    assert item is not None
    assert item["provider"] == "jira" and item["state"] == "CLOSED"
    assert item["body"] == "Details" and item["labels"] == ["bug"]
    assert [person["handle"] for person in item["people"]] == ["Alice", "Bob"]
    assert calls[-1][2]["Authorization"].startswith("Basic ")

    monkeypatch.setattr(settings, "jira_email", "")
    monkeypatch.setattr(settings, "jira_token", "dc-pat")
    provider.fetch_item(ref)
    assert calls[-1][2] == {"Authorization": "Bearer dc-pat"}

    remote = RemoteRef(provider="jira", host="jira.example.com", owner="OPS", repo="")
    with pytest.raises(ProviderUnsupported):
        provider.list_issues(remote)
    with pytest.raises(ProviderUnsupported):
        provider.create_issue(remote, "T")
    with pytest.raises(ProviderUnsupported):
        provider.comment_pull(ref, "x")


def test_github_enterprise_adapter_passes_host_to_ghx(monkeypatch):
    monkeypatch.setattr(settings, "github_hosts", "github.com,ghe.example.com")
    commands = []

    def fake(cmd, timeout=60):
        commands.append(cmd)
        return json.dumps(
            {
                "number": 3,
                "title": "Enterprise issue",
                "url": "https://ghe.example.com/o/r/issues/3",
                "state": "OPEN",
                "author": {"login": "alice"},
                "labels": [],
                "body": "Body",
            }
        )

    monkeypatch.setattr(shell, "_run_cli", fake)
    provider, ref = _resolved("https://ghe.example.com/o/r/issues/3")
    item = provider.fetch_item(ref)
    assert item is not None
    assert item["provider"] == "github" and item["host"] == "ghe.example.com"
    assert commands[-1] == [
        "ghx",
        "issue",
        "view",
        "3",
        "--repo",
        "ghe.example.com/o/r",
        "--json",
    ]


def test_infer_item_source_for_provider_urls(monkeypatch):
    monkeypatch.setattr(settings, "gitea_hosts", "gitea.com")

    gitlab = sources.infer_item_source("https://gitlab.com/group/proj/-/issues/3")
    assert gitlab == {"source": "gitlab", "kind": "issue", "external_id": "gitlab.com/group/proj#3"}

    mr = sources.infer_item_source("https://gitlab.com/group/proj/-/merge_requests/8")
    assert mr["source"] == "gitlab" and mr["kind"] == "pull_request"

    gitea = sources.infer_item_source("https://gitea.com/o/r/issues/5")
    assert gitea["source"] == "gitea" and gitea["kind"] == "issue"

    linear = sources.infer_item_source("https://linear.app/acme/issue/ENG-7/title")
    assert linear["source"] == "linear" and linear["kind"] == "issue"
    assert linear["external_id"] == "linear.app/acme/ENG-7"


def test_fetch_source_for_a_provider_item(monkeypatch):
    monkeypatch.setattr(
        sources,
        "fetch_item_by_url",
        lambda url: {
            "provider": "gitlab",
            "host": "gitlab.com",
            "owner": "group",
            "repo": "proj",
            "kind": "issue",
            "number": 3,
            "title": "A GitLab issue",
            "state": "OPEN",
            "is_draft": False,
            "merged_at": None,
            "created_at": "2026-01-01T00:00:00Z",
            "author": "alice",
            "body": "The body",
            "people": [{"name": "alice", "handle": "alice", "source": "gitlab"}],
        },
    )
    result = sources.fetch_source("gitlab", "https://gitlab.com/group/proj/-/issues/3", None, "")
    assert result["error"] is None
    assert result["title"] == "A GitLab issue"
    assert result["content"] == "The body"
    assert result["metadata"]["provider"] == "gitlab"
    assert result["metadata"]["state"] == "OPEN"
    assert result["metadata"]["author"] == "alice"
    assert result["people"][0]["handle"] == "alice"


def test_gitlab_adapter_fetches_issue_and_merge_request(monkeypatch):
    monkeypatch.setattr(settings, "gitlab_token", "gl-secret")
    seen = {}

    def fake(method, url, *, headers=None, params=None, json=None, timeout=20):
        seen.update(method=method, url=url, headers=headers)
        if url.endswith("/issues/12"):
            return {
                "iid": 12,
                "title": "Bug",
                "description": "Body",
                "state": "opened",
                "web_url": "https://gitlab.com/group/proj/-/issues/12",
                "author": {"username": "alice"},
                "labels": ["bug"],
                "assignees": [{"username": "bob"}],
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-02T00:00:00Z",
            }
        if url.endswith("/merge_requests/4"):
            return {
                "iid": 4,
                "title": "Fix",
                "description": "MR body",
                "state": "merged",
                "draft": False,
                "merged_at": "2026-01-03T00:00:00Z",
                "web_url": "https://gitlab.com/group/proj/-/merge_requests/4",
                "author": {"username": "alice"},
                "labels": [{"name": "ready"}],
                "source_branch": "feature",
                "target_branch": "main",
                "sha": "abc123",
            }
        return None

    monkeypatch.setattr(gitlab, "request_json", fake)

    issue_provider, issue_ref = _resolved("https://gitlab.com/group/proj/-/issues/12")
    assert issue_provider.name == "gitlab"
    issue = issue_provider.fetch_item(issue_ref)
    assert issue is not None
    assert issue["provider"] == "gitlab"
    assert issue["kind"] == "issue"
    assert issue["number"] == 12
    assert issue["state"] == "OPEN"
    assert issue["author"] == "alice"
    assert issue["labels"] == ["bug"]
    assert issue["body"] == "Body"
    assert [person["handle"] for person in issue["people"]] == ["alice", "bob"]
    assert seen["headers"] == {"PRIVATE-TOKEN": "gl-secret"}
    assert "group%2Fproj" in seen["url"]

    mr_provider, mr_ref = _resolved("https://gitlab.com/group/proj/-/merge_requests/4")
    mr = mr_provider.fetch_item(mr_ref)
    assert mr is not None
    assert mr["kind"] == "pull_request"
    assert mr["state"] == "MERGED"
    assert mr["merged_at"] == "2026-01-03T00:00:00Z"
    assert mr["base_branch"] == "main" and mr["head_branch"] == "feature"
    assert mr["head_sha"] == "abc123"


def test_gitlab_adapter_lists_creates_comments_and_reports_failures(monkeypatch):
    module = gitlab
    calls = []

    def fake_list(url, *, headers=None, params=None, limit=100, page_size=100, size_param="per_page", timeout=20):
        calls.append(("list", url, params))
        if url.endswith("/issues"):
            return [{"iid": 1, "title": "I", "state": "opened"}]
        return [{"iid": 2, "title": "MR", "state": "merged", "draft": True}]

    def fake_json(method, url, *, headers=None, params=None, json=None, timeout=20):
        calls.append((method, url, json))
        if method == "POST" and url.endswith("/issues"):
            return {"iid": 9, "title": "New", "state": "opened"}
        if method == "POST" and url.endswith("/notes"):
            return {"id": 1}
        return None

    monkeypatch.setattr(module, "request_list", fake_list)
    monkeypatch.setattr(module, "request_json", fake_json)

    provider = GitLabProvider()
    remote = registry.parse_remote_url("https://gitlab.com/group/proj.git")
    assert remote is not None
    issues = provider.list_issues(remote, state="open", limit=5)
    assert issues is not None and issues[0]["number"] == 1
    pulls = provider.list_pulls(remote, state="merged", limit=5)
    assert pulls is not None and pulls[0]["kind"] == "pull_request"
    assert pulls[0]["is_draft"] is True

    created = provider.create_issue(remote, "New", "Desc")
    assert created is not None and created["number"] == 9
    _, ref = _resolved("https://gitlab.com/group/proj/-/merge_requests/4")
    assert provider.comment_pull(ref, "Looks good") is None
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: None)
    assert provider.comment_pull(ref, "Looks good") == "GitLab did not accept the comment"
    assert provider.fetch_item(ref) is None


def test_gitea_adapter_normalizes_and_writes(monkeypatch):
    module = gitea
    monkeypatch.setattr(settings, "gitea_token", "gt-secret")
    calls = []

    def fake_json(method, url, *, headers=None, params=None, json=None, timeout=20):
        calls.append((method, url, headers, json))
        if url.endswith("/pulls/7"):
            return {
                "number": 7,
                "title": "PR",
                "body": "Body",
                "state": "closed",
                "merged": True,
                "merged_at": "2026-01-04T00:00:00Z",
                "html_url": "https://gitea.com/o/r/pulls/7",
                "user": {"login": "alice"},
                "labels": [{"name": "bug"}],
                "head": {"ref": "feature", "sha": "deadbeef"},
                "base": {"ref": "main"},
            }
        if method == "POST" and url.endswith("/issues"):
            return {"number": 8, "title": "New", "state": "open"}
        if method == "POST" and url.endswith("/comments"):
            return {"id": 1}
        return None

    def fake_list(url, *, headers=None, params=None, limit=100, page_size=50, size_param="limit", timeout=20):
        calls.append(("list", url, params))
        if url.endswith("/issues"):
            return [{"number": 1, "title": "Issue", "state": "open"}]
        return [{"number": 7, "title": "PR", "state": "closed", "merged": True}]

    monkeypatch.setattr(module, "request_json", fake_json)
    monkeypatch.setattr(module, "request_list", fake_list)

    provider = GiteaProvider()
    remote = registry.parse_remote_url("https://gitea.com/o/r.git")
    assert remote is not None
    _, ref = _resolved("https://gitea.com/o/r/pulls/7")
    pr = provider.fetch_item(ref)
    assert pr is not None
    assert pr["provider"] == "gitea" and pr["kind"] == "pull_request"
    assert pr["state"] == "MERGED"
    assert pr["base_branch"] == "main" and pr["head_branch"] == "feature"
    assert pr["author"] == "alice" and pr["labels"] == ["bug"]
    assert calls[0][2] == {"Authorization": "token gt-secret"}

    issues = provider.list_issues(remote, state="open", limit=10)
    assert issues is not None and issues[0]["kind"] == "issue"
    merged_pulls = provider.list_pulls(remote, state="merged", limit=10)
    assert merged_pulls is not None and len(merged_pulls) == 1
    created = provider.create_issue(remote, "New", "Body")
    assert created is not None and created["number"] == 8
    assert provider.comment_pull(ref, "hi") is None
    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: None)
    assert provider.comment_pull(ref, "hi") == "Gitea did not accept the comment"


def test_linear_adapter_reads_an_issue(monkeypatch):
    module = linear
    monkeypatch.setattr(settings, "linear_token", "lin-secret")
    seen = {}

    def fake(method, url, *, headers=None, params=None, json=None, timeout=20):
        seen.update(method=method, url=url, headers=headers, json=json)
        return {
            "data": {
                "issue": {
                    "identifier": "ENG-123",
                    "title": "Fix the parser",
                    "description": "Details",
                    "url": "https://linear.app/acme/issue/ENG-123/fix-the-parser",
                    "createdAt": "2026-01-01T00:00:00Z",
                    "updatedAt": "2026-01-02T00:00:00Z",
                    "state": {"name": "Done", "type": "completed"},
                    "author": {"displayName": "Alice"},
                    "assignee": {"displayName": "Bob"},
                    "labels": {"nodes": [{"name": "bug"}]},
                }
            }
        }

    monkeypatch.setattr(module, "request_json", fake)
    provider, ref = _resolved("https://linear.app/acme/issue/ENG-123/fix-the-parser")
    assert provider.name == "linear"
    issue = provider.fetch_item(ref)
    assert issue is not None
    assert issue["provider"] == "linear"
    assert issue["number"] == "ENG-123"
    assert issue["state"] == "CLOSED"
    assert issue["title"] == "Fix the parser"
    assert issue["labels"] == ["bug"]
    assert issue["author"] == "Alice"
    assert [p["handle"] for p in issue["people"]] == ["Alice", "Bob"]
    assert seen["headers"] == {"Authorization": "lin-secret"}
    assert "issue(id: $id)" in seen["json"]["query"]

    monkeypatch.setattr(module, "request_json", lambda *args, **kwargs: {"errors": [{"message": "nope"}]})
    assert provider.fetch_item(ref) is None

    remote = RemoteRef(provider="linear", host="linear.app", owner="acme", repo="")
    for call in (
        lambda: provider.list_issues(remote, limit=1),
        lambda: provider.list_pulls(remote, limit=1),
        lambda: provider.create_issue(remote, "T"),
        lambda: provider.comment_pull(ref, "x"),
    ):
        with pytest.raises(ProviderUnsupported):
            call()


def test_provider_api_round_trips_gitlab_items(monkeypatch, tmp_path):
    monkeypatch.setattr(
        GitLabProvider,
        "fetch_item",
        lambda self, ref: {
            "provider": "gitlab",
            "host": "gitlab.com",
            "owner": "group",
            "repo": "proj",
            "kind": "issue",
            "number": 12,
            "title": "A GitLab issue",
            "url": "https://gitlab.com/group/proj/-/issues/12",
            "state": "OPEN",
            "author": "alice",
            "labels": ["bug"],
            "body": "Body",
        },
    )
    with TestClient(app) as client:
        providers = {row["name"]: row for row in client.get("/api/providers").json()}
        assert {"github", "gitlab", "gitea", "linear"} <= set(providers)
        assert "issues" in providers["linear"]["capabilities"]
        assert "pull_requests" not in providers["linear"]["capabilities"]

        item = client.get("/api/providers/item", params={"url": "https://gitlab.com/group/proj/-/issues/12"})
        assert item.status_code == 200
        assert item.json()["provider"] == "gitlab"
        assert item.json()["number"] == 12
        assert item.json()["body"] == "Body"

        legacy = client.get("/api/github/issue", params={"url": "https://gitlab.com/group/proj/-/issues/12"})
        assert legacy.status_code == 200
        assert legacy.json()["title"] == "A GitLab issue"

        assert client.get("/api/providers/item", params={"url": "https://example.com/x"}).status_code == 400


def test_provider_repository_endpoints_for_a_gitlab_repository(monkeypatch, tmp_path):
    repo_dir = tmp_path / "repo"
    (repo_dir / ".git").mkdir(parents=True)
    created = []
    monkeypatch.setattr(settings, "gitlab_hosts", "gitlab.com")

    with TestClient(app) as client:
        repository = client.post(
            "/api/repositories",
            json={"path": str(repo_dir), "remote_url": "git@gitlab.com:group/proj.git"},
        ).json()
        created.append(repository["id"])

        issue = {
            "provider": "gitlab",
            "host": "gitlab.com",
            "owner": "group",
            "repo": "proj",
            "kind": "issue",
            "number": 5,
            "title": "GitLab issue",
            "url": "https://gitlab.com/group/proj/-/issues/5",
            "state": "CLOSED",
        }
        monkeypatch.setattr(GitLabProvider, "list_issues", lambda self, remote, state="open", limit=20: [issue])
        monkeypatch.setattr(
            GitLabProvider,
            "list_repo_items",
            lambda self, remote, state="all", limit=1000: {
                "items": [
                    issue,
                    {
                        **issue,
                        "kind": "pull_request",
                        "number": 6,
                        "title": "GitLab MR",
                        "url": "https://gitlab.com/group/proj/-/merge_requests/6",
                        "state": "MERGED",
                    },
                ],
                "failed": [],
            },
        )
        monkeypatch.setattr(
            GitLabProvider,
            "create_issue",
            lambda self, remote, title, body="": {
                **issue,
                "number": 7,
                "title": title,
                "state": "OPEN",
            },
        )

        listed = client.get("/api/providers/issues", params={"repository_id": repository["id"]})
        assert listed.status_code == 200
        assert listed.json()[0]["provider"] == "gitlab"

        # The legacy GitHub route resolves the repository's provider too.
        legacy = client.get("/api/github/issues", params={"repository_id": repository["id"]})
        assert legacy.status_code == 200
        assert legacy.json()[0]["number"] == 5

        stored = client.post(
            "/api/items",
            json={
                "url": "https://gitlab.com/group/proj/-/issues/5",
                "title": "GitLab issue",
                "fetch": False,
            },
        ).json()
        created.append(("item", stored["id"]))

        listing = client.get("/api/providers/repository", params={"repository_id": repository["id"]})
        assert listing.status_code == 200
        assert [row["kind"] for row in listing.json()["items"]] == ["issue", "pull_request"]
        refreshed = client.get(f"/api/items/{stored['id']}").json()
        assert refreshed["metadata_json"]["state"] == "CLOSED"

        legacy_listing = client.get("/api/github/repository", params={"repository_id": repository["id"]})
        assert legacy_listing.status_code == 200
        assert [row["kind"] for row in legacy_listing.json()["items"]] == ["issue", "pr"]

        new_issue = client.post(
            "/api/providers/issues",
            json={"repository_id": repository["id"], "title": "  New issue  ", "body": "Details"},
        )
        assert new_issue.status_code == 200
        assert new_issue.json()["number"] == 7
        assert new_issue.json()["title"] == "New issue"

        blank = client.post("/api/providers/issues", json={"repository_id": repository["id"], "title": " "})
        assert blank.status_code == 400

        for entry in created:
            if isinstance(entry, tuple):
                client.delete(f"/api/items/{entry[1]}")
            else:
                client.delete(f"/api/repositories/{entry}")


def test_provider_comment_for_a_gitlab_merge_request(monkeypatch):
    calls = []

    def fake_comment(self, ref, body):
        calls.append((ref.provider, ref.owner, ref.repo, ref.number, body))
        return None

    monkeypatch.setattr(GitLabProvider, "comment_pull", fake_comment)
    url = "https://gitlab.com/group/proj/-/merge_requests/4"
    with TestClient(app) as client:
        response = client.post("/api/providers/pull/comment", json={"url": url, "body": "  Looks good  "})
        assert response.status_code == 200
        assert response.json() == {"url": url, "commented": True}
        legacy = client.post("/api/github/pull/comment", json={"url": url, "body": "Again"})
        assert legacy.status_code == 200
        assert calls == [
            ("gitlab", "group", "proj", "4", "Looks good"),
            ("gitlab", "group", "proj", "4", "Again"),
        ]
        issue_url = "https://gitlab.com/group/proj/-/issues/12"
        assert client.post("/api/providers/pull/comment", json={"url": issue_url, "body": "x"}).status_code == 400
        assert client.post("/api/providers/pull/comment", json={"url": url, "body": " "}).status_code == 400


def test_provider_settings_overrides_drive_adapters(monkeypatch):
    monkeypatch.setattr(settings, "github_hosts", "github.com")
    monkeypatch.setattr(settings, "gitlab_token", "env-token")
    monkeypatch.setattr(settings, "gitlab_hosts", "gitlab.com")
    monkeypatch.setattr(settings, "gitea_token", "env-gitea")
    monkeypatch.setattr(settings, "gitea_hosts", "gitea.com")
    monkeypatch.setattr(settings, "bitbucket_username", "")
    monkeypatch.setattr(settings, "bitbucket_token", "env-bitbucket")
    monkeypatch.setattr(settings, "bitbucket_hosts", "bitbucket.org")
    monkeypatch.setattr(settings, "azure_devops_token", "env-azure")
    monkeypatch.setattr(settings, "azure_devops_hosts", "dev.azure.com")
    monkeypatch.setattr(settings, "jira_email", "")
    monkeypatch.setattr(settings, "jira_token", "env-jira")
    monkeypatch.setattr(settings, "jira_hosts", "")
    monkeypatch.setattr(settings, "linear_token", "env-linear")
    keys = (
        "github_hosts",
        "gitlab_token",
        "gitlab_hosts",
        "gitea_token",
        "gitea_hosts",
        "bitbucket_username",
        "bitbucket_token",
        "bitbucket_hosts",
        "azure_devops_token",
        "azure_devops_hosts",
        "jira_email",
        "jira_token",
        "jira_hosts",
        "linear_token",
    )
    try:
        with TestClient(app) as client:
            initial = client.get("/api/settings").json()
            assert set(keys) <= set(initial["effective"])
            assert initial["effective"]["gitlab_token"] == "env-token"

            saved = client.patch(
                "/api/settings",
                json={
                    "github_hosts": "github.com,ghe.internal",
                    "gitlab_token": "stored-gitlab",
                    "gitlab_hosts": "gitlab.internal",
                    "gitea_token": "stored-gitea",
                    "gitea_hosts": "gitea.internal",
                    "bitbucket_username": "me@example.com",
                    "bitbucket_token": "stored-bitbucket",
                    "bitbucket_hosts": "bitbucket.org,bitbucket.internal",
                    "azure_devops_token": "stored-azure",
                    "azure_devops_hosts": "dev.azure.com,azure.internal",
                    "jira_email": "me@example.com",
                    "jira_token": "stored-jira",
                    "jira_hosts": "jira.internal",
                    "linear_token": "stored-linear",
                },
            ).json()
            assert saved["effective"]["gitlab_hosts"] == "gitlab.internal"
            assert saved["overrides"]["gitea_hosts"] == "gitea.internal"

            provider, _ = _resolved("https://gitlab.internal/group/proj/-/issues/1")
            assert provider.name == "gitlab"
            assert gitlab._headers() == {"PRIVATE-TOKEN": "stored-gitlab"}
            assert gitea._headers() == {"Authorization": "token stored-gitea"}
            assert bitbucket._headers()["Authorization"].startswith("Basic ")
            assert azure_devops._headers()["Authorization"].startswith("Basic ")
            assert jira._headers()["Authorization"].startswith("Basic ")
            assert linear._headers() == {"Authorization": "stored-linear"}
            remote = registry.parse_remote_url("https://gitea.internal/o/r.git")
            assert remote is not None and remote.provider == "gitea"
            gitlab_remote = registry.parse_remote_url("https://gitlab.internal/group/sub/proj.git")
            assert gitlab_remote is not None and gitlab_remote.provider == "gitlab"
            github_remote = registry.parse_remote_url("git@ghe.internal:o/r.git")
            assert github_remote is not None and github_remote.provider == "github"
            bb_remote = registry.parse_remote_url("https://bitbucket.internal/scm/PROJ/repo.git")
            assert bb_remote is not None and bb_remote.provider == "bitbucket"
            azure_remote = registry.parse_remote_url("https://azure.internal/acme/Platform/_git/api")
            assert azure_remote is not None and azure_remote.provider == "azure_devops"
            assert registry.provider_for_url("https://jira.internal/browse/OPS-7") is not None

            # Clearing a field removes the override so the environment applies.
            cleared = client.patch("/api/settings", json={"gitlab_token": ""}).json()
            assert "gitlab_token" not in cleared["overrides"]
            assert cleared["effective"]["gitlab_token"] == "env-token"
            assert gitlab._headers() == {"PRIVATE-TOKEN": "env-token"}
    finally:
        with Session(engine) as session:
            for key in keys:
                row = session.get(Setting, key)
                if row is not None:
                    session.delete(row)
            session.commit()


def test_provider_catalog_and_validation():
    assert [p.name for p in registry.all_providers()] == [
        "github",
        "gitlab",
        "gitea",
        "bitbucket",
        "azure_devops",
        "jira",
        "linear",
    ]
    with TestClient(app) as client:
        assert client.get("/api/providers/item", params={"url": ""}).status_code == 400
        linear_params = {"provider": "linear", "owner": "T", "repo": "r"}
        assert client.get("/api/providers/issues", params=linear_params).status_code == 400
        unknown_params = {"provider": "unknown", "owner": "o", "repo": "r"}
        assert client.get("/api/providers/issues", params=unknown_params).status_code == 400
