"""The review queue: PRs in the local store with their review-step state."""

import json
import os
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from _task_helpers import create_task
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from agentic import review_queue, review_store
from agentic.config import settings
from agentic.db import engine
from agentic.main import app
from agentic.models.items import Association
from agentic.models.reviews import ReviewRequest
from agentic.review_queue import collect_review_prs, determine_stale_steps, readiness_signal


@pytest.fixture(autouse=True)
def _no_github(monkeypatch):
    """Never shell out to ghx: the queue falls back to the store's own values.

    A test that wants the GitHub fields patches ``review_queue.fetch_github_issue``
    itself.
    """
    review_queue._metadata_cache.clear()
    review_store._DIR_CACHE.clear()
    monkeypatch.setattr(review_queue, "fetch_github_issue", lambda *args, **kwargs: None)


def _marker(step, sha, verdict):
    return f'<!-- {{"step":"{step}","sha":"{sha}","verdict":"{verdict}"}} -->\n'


#: A complete, passing review at one commit, so no step is stale.
ALL_STEPS = {
    "review-pr": "pass",
    "validate-pr": "pass",
    "verify-pr": "pass",
    "analyze-test-coverage": "pass",
    "summarize-behavior-changes": "informational",
    "assess-pr-risk": "fast-track",
    "adversarial-pr-review": "holds",
}


def _write_pr(root, owner, repo, number, sha="abc1234", steps=None, view=True):
    """Lay out a PR review directory the way the skills leave it behind."""
    directory = root / owner / repo / "pull-requests" / str(number)
    directory.mkdir(parents=True)
    for step, verdict in (steps or {}).items():
        (directory / f"{step}.{sha}.md").write_text(_marker(step, sha, verdict) + "# Report\n\nBody.\n")
    if view:
        (directory / "gh-pr-view.md").write_text(
            f"#{number} A pull request\n"
            "OPEN • opened by alice • 1 comment(s)\n\n"
            "Branch:    feature → main\n"
            "Created:   2026-01-12 06:14\n"
            f"URL:       https://github.com/{owner}/{repo}/pull/{number}\n\n"
            "── Comment 1 by bob (2026-01-12 07:00) ──\n\nHello\n"
        )
    return directory


def test_collect_review_prs_reads_markers_and_the_view_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(
        tmp_path,
        "TomzxCode",
        "agentic",
        42,
        sha="abc1234",
        steps=ALL_STEPS,
    )

    prs = collect_review_prs()
    assert len(prs) == 1
    pr = prs[0]
    assert (pr["owner"], pr["name"], pr["repository"], pr["number"]) == (
        "TomzxCode",
        "agentic",
        "TomzxCode/agentic",
        42,
    )
    assert pr["title"] == "A pull request"
    assert (pr["author"], pr["state"]) == ("alice", "OPEN")
    assert pr["url"] == "https://github.com/TomzxCode/agentic/pull/42"
    assert pr["head_commit"] == "abc1234"
    # The last review event is the newest step report's write time.
    assert pr["reviewed_at"] is not None
    assert pr["stale_steps"] == []
    assert pr["readiness"] == "green"
    assert pr["status"] == "ready"
    assert pr["last_comment_by"] == "bob"
    assert pr["last_comment_at"] is not None
    assert pr["steps"]["review-pr"]["verdict"] == "pass"
    assert pr["steps"]["review-pr"]["report"] == "review-pr.abc1234.md"
    assert pr["steps"]["review-pr"]["stale"] is False


def test_an_unchanged_pr_dir_is_not_read_again(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    assert collect_review_prs()[0]["reviewed_steps"] == len(ALL_STEPS)

    reads: list = []
    original = review_store._read_text
    monkeypatch.setattr(review_store, "_read_text", lambda path: reads.append(path) or original(path))
    assert collect_review_prs()[0]["reviewed_steps"] == len(ALL_STEPS)
    assert reads == []


def test_a_report_rewritten_in_place_is_read_again_because_its_mtime_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    assert collect_review_prs()[0]["steps"]["review-pr"]["verdict"] == "pass"

    report = directory / "review-pr.abc1234.md"
    report.write_text(_marker("review-pr", "abc1234", "fail") + "# Report\n\nBody.\n")
    # A same-size rewrite on a coarse filesystem could keep the mtime; make the
    # change explicit so the test pins the mtime signal, not the size one.
    stat = report.stat()
    os.utime(report, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))

    assert collect_review_prs()[0]["steps"]["review-pr"]["verdict"] == "fail"


def test_a_new_report_file_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    assert collect_review_prs()[0]["reviewed_steps"] == 1

    (directory / "validate-pr.abc1234.md").write_text(_marker("validate-pr", "abc1234", "pass") + "# Report\n\nBody.\n")
    assert collect_review_prs()[0]["reviewed_steps"] == 2


def test_a_removed_pr_dir_leaves_the_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    collect_review_prs()
    assert directory in review_store._DIR_CACHE

    for path in directory.iterdir():
        path.unlink()
    directory.rmdir()

    assert collect_review_prs() == []
    assert directory not in review_store._DIR_CACHE


def test_the_view_cache_review_line_reads_as_the_review_decision(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    view = directory / "gh-pr-view.md"
    view.write_text(view.read_text().replace("Branch:", "Review:    approved\nBranch:"))

    assert collect_review_prs()[0]["review_decision"] == "APPROVED"
    # The queue endpoint carries the decision, so the view can mark the row.
    with TestClient(app) as client:
        assert client.get("/api/reviews").json()["prs"][0]["review_decision"] == "APPROVED"


def test_adversarial_review_is_read_with_its_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    (directory / "adversarial-pr-review.abc1234.md").write_text(
        '<!-- {"step":"adversarial-pr-review","sha":"abc1234","verdict":"breaks",'
        '"reproduced_count":2,"unproven_count":1} -->\n# Report\n'
    )

    pr = collect_review_prs()[0]
    step = pr["steps"]["adversarial-pr-review"]
    assert step["verdict"] == "breaks"
    assert step["reproduced_count"] == 2
    assert step["unproven_count"] == 1
    # A reproduced failure is a red light, even though the chain passed.
    assert pr["readiness"] == "red"


def test_surface_reviews_are_read_and_missing_ones_are_not_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    (directory / "review-api-changes.abc1234.md").write_text(_marker("review-api-changes", "abc1234", "pass"))

    pr = collect_review_prs()[0]
    assert pr["steps"]["review-api-changes"]["verdict"] == "pass"
    assert pr["steps"]["review-api-changes"]["stale"] is False
    # A surface with no report is not applicable, not stale.
    assert "review-db-changes" not in pr["stale_steps"]
    assert pr["stale_steps"] == []
    assert pr["readiness"] == "green"


def test_a_failing_surface_review_keeps_the_light_yellow(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    (directory / "review-db-changes.abc1234.md").write_text(_marker("review-db-changes", "abc1234", "fail"))

    pr = collect_review_prs()[0]
    # A surface fail never blocks on its own; it only keeps the PR out of green.
    assert pr["readiness"] == "yellow"


def test_a_surface_report_at_an_older_commit_is_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 7, sha="aaaaaaa", steps={"validate-pr": "pass"})
    (directory / "review-cli-changes.aaaaaaa.md").write_text(_marker("review-cli-changes", "aaaaaaa", "pass"))
    (directory / "review-pr.bbbbbbb.md").write_text(_marker("review-pr", "bbbbbbb", "pass"))
    os.utime(directory / "validate-pr.aaaaaaa.md", (1000, 1000))
    os.utime(directory / "review-cli-changes.aaaaaaa.md", (1000, 1000))
    os.utime(directory / "review-pr.bbbbbbb.md", (2000, 2000))

    pr = collect_review_prs()[0]
    assert pr["steps"]["review-cli-changes"]["stale"] is True
    assert "review-cli-changes" in pr["stale_steps"]
    assert pr["status"] == "needs-review"


def test_a_running_surface_review_marks_its_step_running(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    (directory / "review-api-changes.abc1234.in-progress").touch()

    assert set(collect_review_prs()[0]["in_progress"]) == {"review-api-changes"}


def test_an_in_progress_marker_marks_its_step_running(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    (directory / "validate-pr.abc1234.in-progress").touch()

    pr = collect_review_prs()[0]
    assert set(pr["in_progress"]) == {"validate-pr"}
    assert pr["in_progress"]["validate-pr"]["sha"] == "abc1234"
    assert pr["in_progress"]["validate-pr"]["started_at"] is not None


def test_an_in_progress_marker_for_another_commit_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"})
    # A marker left behind by a run at an older commit is over, not running.
    (directory / "validate-pr.fffffff.in-progress").touch()

    assert collect_review_prs()[0]["in_progress"] == {}


def test_a_running_step_with_no_report_yet_is_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={})
    (directory / "analyze-test-coverage.abc1234.in-progress").touch()

    assert set(collect_review_prs()[0]["in_progress"]) == {"analyze-test-coverage"}


def test_a_running_marker_at_a_newer_github_head_is_shown(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    # The head moved past the last report; ghx knows the commit the step runs on.
    (directory / "validate-pr.fffffff.in-progress").touch()
    monkeypatch.setattr(
        review_queue,
        "fetch_github_issue",
        lambda *args, **kwargs: {"head_sha": "fffffff"},
    )

    prs = collect_review_prs()
    assert prs[0]["in_progress"] == {}
    review_queue.enrich_from_github(prs)
    assert set(prs[0]["in_progress"]) == {"validate-pr"}
    assert prs[0]["in_progress"]["validate-pr"]["sha"] == "fffffff"


def test_a_step_that_does_not_cover_the_newest_commit_is_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 7, sha="aaaaaaa", steps={"validate-pr": "pass"})
    # A newer review at a second commit makes the validate report stale.
    (directory / "review-pr.bbbbbbb.md").write_text(_marker("review-pr", "bbbbbbb", "pass"))
    import os

    os.utime(directory / "validate-pr.aaaaaaa.md", (1000, 1000))
    os.utime(directory / "review-pr.bbbbbbb.md", (2000, 2000))

    pr = collect_review_prs()[0]
    assert pr["head_commit"] == "bbbbbbb"
    assert pr["steps"]["validate-pr"]["stale"] is True
    assert pr["steps"]["review-pr"]["stale"] is False
    # A stale validate cuts the chain: verify and review are stale too.
    assert "verify-pr" in pr["stale_steps"] and "review-pr" in pr["stale_steps"]
    assert pr["status"] == "needs-review"


def test_reviewed_at_is_the_newest_step_report(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 5, sha="aaaaaaa", steps={"validate-pr": "pass"})
    # A newer report from another step makes it the last review event.
    (directory / "review-pr.bbbbbbb.md").write_text(_marker("review-pr", "bbbbbbb", "pass"))
    os.utime(directory / "validate-pr.aaaaaaa.md", (1000, 1000))
    os.utime(directory / "review-pr.bbbbbbb.md", (2000, 2000))

    pr = collect_review_prs()[0]
    assert pr["reviewed_at"] == datetime.fromtimestamp(2000)


def test_report_alias_without_a_commit_still_reports_its_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 9, sha="abc1234", steps={}, view=False)
    (directory / "validate-pr.report.md").write_text(_marker("validate-pr", "abc1234", "pass"))

    pr = collect_review_prs()[0]
    assert pr["steps"]["validate-pr"]["verdict"] == "pass"
    assert pr["steps"]["validate-pr"]["commit"] == ""
    assert pr["head_commit"] == ""


def test_bare_repo_layout_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "solo", "agentic", 3, sha="abc1234", steps={"review-pr": "pass"})
    # Rewrite the layout as {repo}/pull-requests/{n} (no owner level).
    bare = tmp_path / "agentic" / "pull-requests" / "3"
    bare.parent.mkdir(parents=True)
    (tmp_path / "solo" / "agentic" / "pull-requests" / "3").rename(bare)

    prs = collect_review_prs()
    assert len(prs) == 1 and prs[0]["repository"] == "agentic" and prs[0]["owner"] == ""


def test_determine_stale_steps_gates_the_chain():
    steps = {
        "assess-pr-risk": {"commit": "abc"},
        "summarize-behavior-changes": {"commit": "abc"},
        "adversarial-pr-review": {"commit": "abc"},
        "analyze-test-coverage": {"commit": "abc"},
        "validate-pr": {"commit": "old"},
    }
    assert determine_stale_steps(steps, "abc") == ["validate-pr", "verify-pr", "review-pr"]
    steps["verify-pr"] = {"commit": "abc"}
    assert determine_stale_steps(steps, "abc") == ["validate-pr", "verify-pr", "review-pr"]


def test_determine_stale_steps_reads_the_advisory_steps_independently():
    steps = {
        "assess-pr-risk": {"commit": "abc"},
        "summarize-behavior-changes": {"commit": "abc"},
        "analyze-test-coverage": {"commit": "abc"},
        "validate-pr": {"commit": "abc"},
        "verify-pr": {"commit": "abc"},
        "review-pr": {"commit": "abc"},
    }
    # The adversarial review is always applicable, so a missing one is stale.
    assert determine_stale_steps(steps, "abc") == ["adversarial-pr-review"]
    steps["adversarial-pr-review"] = {"commit": "abc"}
    assert determine_stale_steps(steps, "abc") == []
    # A surface review is stale only when a report exists for an older commit.
    steps["review-db-changes"] = {"commit": "old"}
    assert determine_stale_steps(steps, "abc") == ["review-db-changes"]


def test_readiness_signal_red_yellow_green():
    def steps(key, verdict):
        return {key: {"verdict": verdict}}

    assert readiness_signal(steps("review-pr", "pass"), [], False) == "green"
    assert readiness_signal(steps("review-pr", "fail"), [], False) == "red"
    assert readiness_signal(steps("assess-pr-risk", "hold"), [], False) == "red"
    assert readiness_signal(steps("adversarial-pr-review", "breaks"), [], False) == "red"

    def ready(**extra):
        return {"review-pr": {"verdict": "pass"}, **extra}

    # An unproven adversarial review or a failing surface keeps green off but
    # does not block.
    assert readiness_signal(ready(), [], False) == "green"
    assert readiness_signal(ready(**{"adversarial-pr-review": {"verdict": "unproven"}}), [], False) == "yellow"
    assert readiness_signal(ready(**{"review-api-changes": {"verdict": "fail"}}), [], False) == "yellow"
    assert readiness_signal(ready(**{"review-api-changes": {"verdict": "pass"}}), [], False) == "green"
    # A stale step or a draft keeps a passing review yellow.
    assert readiness_signal(steps("review-pr", "pass"), ["review-pr"], False) == "yellow"
    assert readiness_signal(steps("review-pr", "pass"), [], True) == "yellow"


def test_review_queue_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    directory = _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    (directory / "verify-pr.abc1234.in-progress").touch()

    with TestClient(app) as client:
        queue = client.get("/api/reviews").json()
        assert queue["counts"] == {"total": 1, "ready": 1, "blocked": 0}
        assert queue["root"] == str(tmp_path)
        pr = queue["prs"][0]
        assert pr["repository"] == "TomzxCode/agentic" and pr["number"] == 42
        # A report-only row belongs to the personal queue.
        assert pr["review_scope"] == "me"
        assert pr["steps"]["review-pr"]["verdict"] == "pass"
        assert pr["in_progress"]["verify-pr"]["sha"] == "abc1234"
        assert pr["in_progress"]["verify-pr"]["started_at"] is not None

        report = client.get(
            "/api/reviews/report/42/review-pr.abc1234.md",
            params={"repository": "TomzxCode/agentic"},
        ).json()
        assert "Body." in report["content"]

        assert (
            client.get("/api/reviews/report/42/missing.md", params={"repository": "TomzxCode/agentic"}).status_code
            == 404
        )


def test_review_queue_endpoint_merges_a_tracked_item(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"}, view=False)

    with TestClient(app) as client:
        item = client.post(
            "/api/items",
            json={
                "url": "https://github.com/TomzxCode/agentic/pull/42",
                "fetch": False,
                "metadata_json": {"state": "MERGED", "is_draft": False, "author": "carol"},
            },
        ).json()
        pr = client.get("/api/reviews").json()["prs"][0]
        assert pr["item_id"] == item["id"]
        assert pr["state"] == "MERGED" and pr["author"] == "carol"
        client.delete(f"/api/items/{item['id']}")


def test_review_queue_marks_a_pull_request_past_the_review_slo(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    now = datetime.now(UTC)
    rows = [
        ReviewRequest(
            repository="slo/repo",
            number=1,
            source="requested",
            state="OPEN",
            # The scan only saw it recently, but the timeline dates the ready
            # for review event days ago: that is the wait the SLO counts.
            first_seen_at=now - timedelta(hours=2),
            ready_for_review_at=now - timedelta(days=2, hours=3),
        ),
        ReviewRequest(
            repository="slo/repo",
            number=2,
            source="requested",
            state="OPEN",
            first_seen_at=now - timedelta(hours=2),
        ),
        ReviewRequest(
            repository="slo/repo",
            number=3,
            source="reviewed",
            state="OPEN",
            first_seen_at=now - timedelta(days=3),
        ),
        ReviewRequest(
            repository="slo/repo",
            number=4,
            source="requested",
            state="OPEN",
            draft=True,
            first_seen_at=now - timedelta(days=3),
        ),
        ReviewRequest(
            repository="slo/repo",
            number=5,
            source="requested",
            state="MERGED",
            first_seen_at=now - timedelta(days=3),
        ),
        # No ready for review event: the wait falls back to first seen.
        ReviewRequest(
            repository="slo/repo",
            number=6,
            source="requested",
            state="OPEN",
            first_seen_at=now - timedelta(days=2, hours=3),
        ),
    ]
    with TestClient(app) as client:
        with Session(engine) as session:
            for row in rows:
                session.add(row)
            session.commit()
        client.patch("/api/settings", json={"review_slo": "1d"})
        try:
            prs = {pr["number"]: pr for pr in client.get("/api/reviews").json()["prs"]}
            # Only an open pull request that still awaits the review, and has
            # waited longer than the SLO, carries the wait and the SLO.
            assert prs[1]["slo_seconds"] == 86400
            assert abs(prs[1]["slo_wait_seconds"] - (2 * 86400 + 3 * 3600)) < 60
            assert prs[6]["slo_seconds"] == 86400
            assert abs(prs[6]["slo_wait_seconds"] - (2 * 86400 + 3 * 3600)) < 60
            for number in (2, 3, 4, 5):
                assert prs[number]["slo_wait_seconds"] is None
                assert prs[number]["slo_seconds"] is None
        finally:
            client.patch("/api/settings", json={"review_slo": ""})
            with Session(engine) as session:
                for row in session.exec(select(ReviewRequest).where(ReviewRequest.repository == "slo/repo")).all():
                    session.delete(row)
                session.commit()


def test_review_queue_reports_the_tasks_a_tracked_pr_is_associated_to(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"}, view=False)

    with TestClient(app) as client:
        item = client.post(
            "/api/items",
            json={"url": "https://github.com/TomzxCode/agentic/pull/42", "fetch": False},
        ).json()
        task = create_task(client, {"title": "Land the PR"}).json()
        # Link the item to the task directly: the associate endpoint would fetch
        # the item from GitHub, which a unit test must not do.
        with Session(engine) as session:
            session.add(Association(task_id=task["id"], item_id=item["id"], note=""))
            session.commit()

        pr = client.get("/api/reviews").json()["prs"][0]
        assert pr["task_ids"] == [task["id"]]

        client.delete(f"/api/tasks/{task['id']}")
        client.delete(f"/api/items/{item['id']}")


def test_review_queue_pr_with_no_task_reports_no_task_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps={"review-pr": "pass"}, view=False)

    with TestClient(app) as client:
        item = client.post(
            "/api/items",
            json={"url": "https://github.com/TomzxCode/agentic/pull/42", "fetch": False},
        ).json()
        pr = client.get("/api/reviews").json()["prs"][0]
        assert pr["item_id"] == item["id"]
        assert pr["task_ids"] == []
        client.delete(f"/api/items/{item['id']}")


def test_task_review_queue_is_scoped_to_the_tasks_own_prs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)
    # A second PR the task does not link, so the scoped read can be told apart.
    _write_pr(tmp_path, "TomzxCode", "agentic", 7, sha="abc1234", steps={"review-pr": "pass"})

    with TestClient(app) as client:
        item = client.post(
            "/api/items",
            json={"url": "https://github.com/TomzxCode/agentic/pull/42", "fetch": False},
        ).json()
        task = create_task(client, {"title": "Land the PR"}).json()
        with Session(engine) as session:
            session.add(Association(task_id=task["id"], item_id=item["id"], note=""))
            session.commit()

        queue = client.get(f"/api/reviews/task/{task['id']}").json()
        assert queue["counts"] == {"total": 1, "ready": 1, "blocked": 0}
        assert [pr["number"] for pr in queue["prs"]] == [42]
        assert queue["prs"][0]["task_ids"] == [task["id"]]
        assert queue["prs"][0]["steps"]["review-pr"]["verdict"] == "pass"

        # An unknown task has no queue rather than an empty one.
        assert client.get("/api/reviews/task/missing").status_code == 404

        client.delete(f"/api/tasks/{task['id']}")
        client.delete(f"/api/items/{item['id']}")


def test_task_review_queue_is_empty_when_the_task_links_no_pr(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS)

    with TestClient(app) as client:
        task = create_task(client, {"title": "No PR"}).json()
        queue = client.get(f"/api/reviews/task/{task['id']}").json()
        assert queue["counts"]["total"] == 0 and queue["prs"] == []
        client.delete(f"/api/tasks/{task['id']}")


def test_github_fields_come_from_ghx(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS, view=False)
    monkeypatch.setattr(
        review_queue,
        "fetch_github_issue",
        lambda *args, **kwargs: {
            "title": "Fetched from ghx",
            "url": "https://github.com/TomzxCode/agentic/pull/42",
            "author": "dave",
            "state": "OPEN",
            "is_draft": False,
            "created_at": "2026-02-01T00:00:00Z",
            "review_decision": "APPROVED",
        },
    )

    prs = collect_review_prs()
    review_queue.enrich_from_github(prs)
    pr = prs[0]
    assert pr["title"] == "Fetched from ghx"
    assert pr["author"] == "dave"
    assert pr["created_at"] == "2026-02-01T00:00:00Z"
    assert pr["review_decision"] == "APPROVED"
    # A second pass reuses the cached lookup rather than shelling out again.
    calls: list = []
    monkeypatch.setattr(review_queue, "fetch_github_issue", lambda *args, **kwargs: calls.append(args))
    prs[0]["title"] = "stale"
    review_queue.enrich_from_github(prs)
    assert prs[0]["title"] == "Fetched from ghx"
    assert calls == []


def test_github_lookups_run_together(monkeypatch):
    """Each PR's ghx lookup is a subprocess wait, so they overlap."""
    barrier = threading.Barrier(2, timeout=5)

    def fetch(owner, name, number, kind="issue"):
        barrier.wait()
        return {"title": f"PR {number}", "author": "", "state": "OPEN"}

    monkeypatch.setattr(review_queue, "fetch_github_issue", fetch)
    prs = [
        {"owner": "TomzxCode", "name": "agentic", "number": 901},
        {"owner": "TomzxCode", "name": "agentic", "number": 902},
    ]
    review_queue.enrich_from_github(prs)
    assert [pr["title"] for pr in prs] == ["PR 901", "PR 902"]


def test_metadata_cache_survives_a_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "sdlc_dir", tmp_path)
    _write_pr(tmp_path, "TomzxCode", "agentic", 42, sha="abc1234", steps=ALL_STEPS, view=False)
    monkeypatch.setattr(
        review_queue,
        "fetch_github_issue",
        lambda *args, **kwargs: {"title": "Fetched from ghx", "head_sha": "abc1234"},
    )
    prs = collect_review_prs()
    review_queue.enrich_from_github(prs)
    assert review_queue.save_metadata_cache() == 1

    # A new process starts with an empty cache and reads the saved one.
    review_queue._metadata_cache.clear()
    assert review_queue.load_metadata_cache() == 1

    calls: list = []
    monkeypatch.setattr(review_queue, "fetch_github_issue", lambda *args, **kwargs: calls.append(args))
    prs = collect_review_prs()
    review_queue.enrich_from_github(prs)
    assert prs[0]["title"] == "Fetched from ghx"
    assert calls == []


def test_an_expired_lookup_is_not_restored(tmp_path, monkeypatch):
    path = review_queue._cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": review_queue.CACHE_VERSION,
                "entries": [["TomzxCode", "agentic", 42, time.time() - 3600, {"title": "Old"}]],
            }
        )
    )

    assert review_queue.load_metadata_cache() == 0
    assert review_queue._metadata_cache == {}


def test_a_failed_lookup_is_not_persisted(monkeypatch):
    review_queue._metadata_cache[("tomzxcode", "agentic", 42)] = (time.monotonic(), None)
    assert review_queue.save_metadata_cache() == 0
