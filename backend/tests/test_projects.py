"""Projects: CRUD, task association, filtering, and delete detachment."""

from __future__ import annotations

import json
from pathlib import Path

from _task_helpers import create_task
from fastapi.testclient import TestClient
from sqlmodel import Session

from agentic.db import engine
from agentic.main import app
from agentic.models.system import Setting
from agentic.routers import agent_runs as agents_router
from agentic.services.prompts import build_context_prompt
from agentic.task_statuses import DEFAULT_TASK_STATUSES


def _clear_global_statuses() -> None:
    with Session(engine) as session:
        row = session.get(Setting, "task_statuses")
        if row is not None:
            session.delete(row)
            session.commit()


def test_project_lifecycle_and_task_association():
    with TestClient(app) as client:
        assert client.post("/api/projects", json={"name": "   "}).status_code == 400
        assert client.get("/api/projects/missing").status_code == 404

        created = client.post("/api/projects", json={"name": "  Atlas  ", "description": "the map"})
        assert created.status_code == 201
        project = created.json()
        assert project["name"] == "Atlas"
        assert project["description"] == "the map"
        assert project["task_count"] == 0

        listed = client.get("/api/projects").json()
        assert any(row["id"] == project["id"] and row["task_count"] == 0 for row in listed)

        updated = client.patch(f"/api/projects/{project['id']}", json={"name": "Atlas v2", "description": "new"}).json()
        assert updated["name"] == "Atlas v2"
        assert updated["description"] == "new"
        assert client.patch(f"/api/projects/{project['id']}", json={"name": "  "}).status_code == 400
        assert client.patch("/api/projects/missing", json={"name": "x"}).status_code == 404

        task = create_task(client, {"title": "Mapped", "project_id": project["id"]}).json()
        assert task["project_id"] == project["id"]
        assert task["project_name"] == "Atlas v2"
        assert client.get(f"/api/projects/{project['id']}").json()["task_count"] == 1

        filtered = client.get("/api/tasks", params={"project_id": project["id"]}).json()
        assert [row["id"] for row in filtered] == [task["id"]]

        detached = client.patch(f"/api/tasks/{task['id']}", json={"project_id": None})
        assert detached.status_code == 422
        assert client.patch(f"/api/tasks/{task['id']}", json={"project_id": "missing"}).status_code == 404
        assert client.delete(f"/api/projects/{project['id']}").status_code == 409
        assert client.delete("/api/projects/missing").status_code == 404

        client.delete(f"/api/tasks/{task['id']}")
        assert client.delete(f"/api/projects/{project['id']}").status_code == 204
        assert client.post("/api/tasks", json={"title": "No project"}).status_code == 422


def _repo(client, path: Path) -> dict:
    path.mkdir(parents=True, exist_ok=True)
    (path / ".git").mkdir(exist_ok=True)
    return client.post("/api/repositories", json={"path": str(path)}).json()


def test_project_repositories_lifecycle(tmp_path: Path):
    with TestClient(app) as client:
        alpha = _repo(client, tmp_path / "alpha")
        beta = _repo(client, tmp_path / "beta")
        project_ids: list[str] = []
        try:
            created = client.post(
                "/api/projects",
                json={"name": "Atlas", "repository_ids": [alpha["id"], beta["id"], alpha["id"], "missing"]},
            )
            assert created.status_code == 201
            project = created.json()
            project_ids.append(project["id"])
            assert sorted(project["repository_ids"]) == sorted([alpha["id"], beta["id"]])

            listed = next(row for row in client.get("/api/projects").json() if row["id"] == project["id"])
            assert sorted(listed["repository_ids"]) == sorted([alpha["id"], beta["id"]])
            fetched = client.get(f"/api/projects/{project['id']}").json()
            assert sorted(fetched["repository_ids"]) == sorted([alpha["id"], beta["id"]])

            single = client.patch(f"/api/projects/{project['id']}", json={"repository_ids": [alpha["id"]]}).json()
            assert single["repository_ids"] == [alpha["id"]]
            unchanged = client.patch(f"/api/projects/{project['id']}", json={"repository_ids": None}).json()
            assert unchanged["repository_ids"] == [alpha["id"]]
            cleared = client.patch(f"/api/projects/{project['id']}", json={"repository_ids": []}).json()
            assert cleared["repository_ids"] == []

            client.patch(f"/api/projects/{project['id']}", json={"repository_ids": [alpha["id"], beta["id"]]})
            assert client.delete(f"/api/repositories/{beta['id']}").status_code == 204
            assert client.get(f"/api/projects/{project['id']}").json()["repository_ids"] == [alpha["id"]]

            assert client.delete(f"/api/projects/{project['id']}").status_code == 204
            project_ids.remove(project["id"])
            assert client.get(f"/api/projects/{project['id']}").status_code == 404
        finally:
            for project_id in project_ids:
                client.delete(f"/api/projects/{project_id}")
            client.delete(f"/api/repositories/{alpha['id']}")
            client.delete(f"/api/repositories/{beta['id']}")


def test_context_prompt_includes_project():
    prompt = build_context_prompt(
        {
            "title": "T",
            "description": "",
            "status": "open",
            "priority": 1,
            "project": {"name": "Atlas", "description": "the map"},
            "worktrees": [],
        },
        [],
    )
    assert "## Project: Atlas" in prompt
    assert "the map" in prompt


def test_project_executor_defaults_are_inherited_with_null_task_values(monkeypatch):
    async def _no_enqueue(run_id: str) -> None:
        return None

    monkeypatch.setattr(agents_router, "enqueue_run", _no_enqueue)
    with TestClient(app) as client:
        default_harness = next(h for h in client.get("/api/harnesses").json() if h["is_default"])
        harness = client.post(
            "/api/harnesses",
            json={"name": "Project Executor", "command": "project-acp", "model": "executor/model"},
        ).json()
        project = client.post(
            "/api/projects",
            json={
                "name": "Inherited",
                "harness_id": harness["id"],
                "model": "project/model",
            },
        ).json()
        assert project["harness_id"] == harness["id"]
        assert project["model"] == "project/model"

        task = create_task(client, {"title": "Child", "project_id": project["id"]}).json()
        assert task["harness_id"] is None
        assert task["model"] is None
        assert task["effective_harness_id"] == harness["id"]
        assert task["effective_model"] == "project/model"

        # Changing the project default flows to the task without a task edit.
        client.patch(f"/api/projects/{project['id']}", json={"model": "project/model-2"})
        reread = client.get(f"/api/tasks/{task['id']}").json()
        assert reread["model"] is None
        assert reread["effective_model"] == "project/model-2"

        # A run with no per-run override uses the inherited executor/model.
        run = client.post(f"/api/tasks/{task['id']}/runs", json={"prompt": "x"}).json()
        assert run["harness_id"] == harness["id"]
        assert run["requested_model"] == "project/model-2"

        # Clearing a task override restores inheritance.
        overridden = client.patch(
            f"/api/tasks/{task['id']}",
            json={"harness_id": default_harness["id"], "model": "task/model"},
        ).json()
        assert overridden["harness_id"] == default_harness["id"]
        assert overridden["model"] == "task/model"
        cleared = client.patch(f"/api/tasks/{task['id']}", json={"model": None}).json()
        assert cleared["model"] is None
        assert cleared["effective_model"] == "project/model-2"
        cleared_executor = client.patch(f"/api/tasks/{task['id']}", json={"harness_id": None}).json()
        assert cleared_executor["harness_id"] is None
        assert cleared_executor["effective_harness_id"] == harness["id"]

        # Clearing the project defaults falls back to the app default executor.
        client.patch(f"/api/projects/{project['id']}", json={"harness_id": None, "model": None})
        fallback = client.get(f"/api/tasks/{task['id']}").json()
        assert fallback["effective_harness_id"] == default_harness["id"]

        # Deleting the default harness clears it from projects too.
        client.patch(f"/api/projects/{project['id']}", json={"harness_id": harness["id"]})
        assert client.delete(f"/api/harnesses/{harness['id']}").status_code == 204
        assert client.get(f"/api/projects/{project['id']}").json()["harness_id"] is None

        client.delete(f"/api/tasks/{task['id']}")
        client.delete(f"/api/projects/{project['id']}")


def test_project_statuses_start_from_global_and_scope_tasks():
    _clear_global_statuses()
    task_ids: list[str] = []
    project_ids: list[str] = []
    try:
        with TestClient(app) as client:
            global_statuses = [
                *[dict(status) for status in DEFAULT_TASK_STATUSES],
                {"value": "deployed", "label": "Deployed", "emoji": "🚀", "closed": False},
            ]
            response = client.patch("/api/settings", json={"task_statuses": json.dumps(global_statuses)})
            assert response.status_code == 200, response.text

            defaulted = client.post("/api/projects", json={"name": "From global"}).json()
            project_ids.append(defaulted["id"])
            assert defaulted["task_statuses"] == global_statuses

            statuses = [
                {"value": "ready", "label": "Ready", "emoji": "🟢", "closed": False},
                {"value": "review", "label": "Review", "emoji": "👀", "closed": False},
                {"value": "shipped", "label": "Shipped", "emoji": "🚀", "closed": True},
                {"value": "done", "label": "Done", "emoji": "✅", "closed": True},
                {"value": "archived", "label": "Archived", "emoji": "📦", "closed": True},
            ]
            project = client.post("/api/projects", json={"name": "Custom flow", "task_statuses": statuses}).json()
            project_ids.append(project["id"])
            assert [row["value"] for row in project["task_statuses"]] == [
                "ready",
                "review",
                "shipped",
                "done",
                "archived",
            ]

            # New tasks default to the project's first in-flight status.
            inherited = create_task(client, {"title": "Inherited", "project_id": project["id"]}).json()
            task_ids.append(inherited["id"])
            assert inherited["status"] == "ready"

            # Project statuses are accepted; statuses outside the project are not.
            reviewing = client.post(
                "/api/tasks", json={"title": "Reviewing", "project_id": project["id"], "status": "review"}
            ).json()
            task_ids.append(reviewing["id"])
            assert reviewing["status"] == "review"
            rejected = create_task(client, {"title": "Bad", "project_id": project["id"], "status": "open"})
            assert rejected.status_code == 422
            assert client.patch(f"/api/tasks/{reviewing['id']}", json={"status": "open"}).status_code == 422

            # A status still used by a project task cannot be removed from the project.
            without_review = [row for row in statuses if row["value"] != "review"]
            blocked = client.patch(f"/api/projects/{project['id']}", json={"task_statuses": without_review})
            assert blocked.status_code == 422
            assert "still in use" in blocked.json()["detail"]
            invalid = client.patch(
                f"/api/projects/{project['id']}",
                json={"task_statuses": [row for row in statuses if row["value"] != "done"]},
            )
            assert invalid.status_code == 422
            assert client.patch(f"/api/tasks/{reviewing['id']}", json={"status": "shipped"}).status_code == 200
            assert (
                client.patch(f"/api/projects/{project['id']}", json={"task_statuses": without_review}).status_code
                == 200
            )

            # Moving to another project whose vocabulary lacks the status uses its default.
            moved = client.patch(f"/api/tasks/{reviewing['id']}", json={"project_id": defaulted["id"]}).json()
            assert moved["status"] == "open"
    finally:
        with TestClient(app) as client:
            for task_id in task_ids:
                client.delete(f"/api/tasks/{task_id}")
            for project_id in project_ids:
                client.delete(f"/api/projects/{project_id}")
        _clear_global_statuses()


def test_bulk_update_tasks_sets_project_and_maps_statuses():
    with TestClient(app) as client:
        source = client.post("/api/projects", json={"name": "Bulk source"}).json()
        statuses = [
            {"value": "ready", "label": "Ready", "emoji": "🟢", "closed": False},
            {"value": "review", "label": "Review", "emoji": "👀", "closed": False},
            {"value": "done", "label": "Done", "emoji": "✅", "closed": True},
            {"value": "archived", "label": "Archived", "emoji": "📦", "closed": True},
        ]
        target = client.post("/api/projects", json={"name": "Bulk target", "task_statuses": statuses}).json()
        task_ids: list[str] = []
        try:
            first = create_task(client, {"title": "Bulk move A", "project_id": source["id"]}).json()
            second = create_task(client, {"title": "Bulk move B", "project_id": source["id"]}).json()
            task_ids.extend([first["id"], second["id"]])

            result = client.post(
                "/api/tasks/bulk",
                json={"ids": [first["id"], second["id"], "missing"], "project_id": target["id"]},
            )
            assert result.status_code == 200
            body = result.json()
            assert body["missing"] == ["missing"]
            assert {task["project_id"] for task in body["updated"]} == {target["id"]}
            assert {task["status"] for task in body["updated"]} == {"ready"}

            detail = client.get(f"/api/tasks/{first['id']}").json()
            event = next(e for e in detail["timeline"] if e["type"] == "updated")
            assert event["data_json"]["changes"]["project_id"]["to"] == target["id"]

            # Moving back with an explicit status uses the target project's status list.
            moved = client.post(
                "/api/tasks/bulk",
                json={"ids": [first["id"]], "project_id": source["id"], "status": "open"},
            )
            assert moved.status_code == 200
            assert moved.json()["updated"][0]["project_id"] == source["id"]
            assert moved.json()["updated"][0]["status"] == "open"

            # A status from the source project is rejected for the target project,
            # without moving the task.
            invalid = client.post(
                "/api/tasks/bulk",
                json={"ids": [first["id"]], "project_id": target["id"], "status": "open"},
            )
            assert invalid.status_code == 422
            assert client.get(f"/api/tasks/{first['id']}").json()["project_id"] == source["id"]
            assert client.post("/api/tasks/bulk", json={"ids": [first["id"]], "project_id": None}).status_code == 422
            assert (
                client.post("/api/tasks/bulk", json={"ids": [first["id"]], "project_id": "missing"}).status_code == 404
            )
        finally:
            with TestClient(app) as client:
                for task_id in task_ids:
                    client.delete(f"/api/tasks/{task_id}")
                client.delete(f"/api/projects/{target['id']}")
                client.delete(f"/api/projects/{source['id']}")
