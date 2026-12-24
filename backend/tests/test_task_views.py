"""Saved task list views: CRUD, validation, defaults, and cleanup."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agentic.main import app


def test_task_view_lifecycle():
    created_ids: list[str] = []
    try:
        with TestClient(app) as client:
            assert client.post("/api/task-views", json={"name": "   "}).status_code == 400
            assert (
                client.post(
                    "/api/task-views",
                    json={"name": "Bad config", "config": {"sort_dir": "up"}},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/task-views",
                    json={"name": "Bad window", "config": {"deadline_window": 0}},
                ).status_code
                == 422
            )

            created = client.post(
                "/api/task-views",
                json={
                    "name": "  Mine  ",
                    "config": {
                        "filters": {
                            "search": " fix ",
                            "tags": ["bug", " bug ", "", "ui"],
                            "people": ["p1", "p1"],
                        },
                        "group_by": "status",
                        "sub_group_by": "status",
                        "sort_by": "priority",
                        "sort_dir": "asc",
                        "columns": [
                            {"id": "title", "visible": True},
                            {"id": "title", "visible": False},
                        ],
                        "deadline_window": 14,
                    },
                },
            )
            assert created.status_code == 201
            view = created.json()
            created_ids.append(view["id"])
            assert view["name"] == "Mine"
            config = view["config"]
            assert config["filters"]["search"] == "fix"
            assert config["filters"]["tags"] == ["bug", "ui"]
            assert config["filters"]["people"] == ["p1"]
            assert config["group_by"] == "status"
            assert config["sub_group_by"] == ""
            assert config["sort_by"] == "priority"
            assert config["sort_dir"] == "asc"
            assert config["columns"] == [{"id": "title", "visible": True}]
            assert config["deadline_window"] == 14

            defaults = client.post("/api/task-views", json={"name": "Defaults"})
            assert defaults.status_code == 201
            defaults_view = defaults.json()
            created_ids.append(defaults_view["id"])
            assert defaults_view["config"] == {
                "filters": {
                    "search": "",
                    "tags": [],
                    "people": [],
                    "statuses": [],
                    "priorities": [],
                    "repositories": [],
                    "projects": [],
                    "harnesses": [],
                    "models": [],
                    "requesters": [],
                    "deadlines": [],
                    "states": [],
                },
                "group_by": "",
                "sub_group_by": "",
                "sort_by": "updated",
                "sort_dir": "desc",
                "columns": [],
                "deadline_window": 7,
            }

            assert client.post("/api/task-views", json={"name": " mine "}).status_code == 409

            listed = client.get("/api/task-views").json()
            names = [row["name"] for row in listed]
            assert names.index("Defaults") < names.index("Mine")

            fetched = client.get(f"/api/task-views/{view['id']}")
            assert fetched.status_code == 200
            assert fetched.json()["name"] == "Mine"

            updated = client.patch(
                f"/api/task-views/{view['id']}",
                json={"name": "Mine 2", "config": {"sort_by": "deadline", "deadline_window": 30}},
            )
            assert updated.status_code == 200
            updated_view = updated.json()
            assert updated_view["name"] == "Mine 2"
            assert updated_view["config"]["sort_by"] == "deadline"
            assert updated_view["config"]["deadline_window"] == 30
            assert updated_view["config"]["filters"]["tags"] == []

            assert client.patch(f"/api/task-views/{view['id']}", json={"name": "  "}).status_code == 400
            assert client.patch(f"/api/task-views/{view['id']}", json={"name": "defaults"}).status_code == 409
            assert client.patch("/api/task-views/missing", json={"name": "x"}).status_code == 404
            assert client.get("/api/task-views/missing").status_code == 404

            assert client.delete(f"/api/task-views/{view['id']}").status_code == 204
            created_ids.remove(view["id"])
            assert client.get(f"/api/task-views/{view['id']}").status_code == 404
            assert client.delete(f"/api/task-views/{view['id']}").status_code == 404
    finally:
        with TestClient(app) as client:
            for view_id in created_ids:
                client.delete(f"/api/task-views/{view_id}")
