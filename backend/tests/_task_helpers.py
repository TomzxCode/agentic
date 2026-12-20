"""Task-creation helper for tests: every task belongs to a project."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient


def _project_for_current_statuses(client: TestClient) -> str:
    settings = client.get("/api/settings").json()
    effective = settings.get("effective", {})
    current = json.loads(effective.get("task_statuses") or "[]")
    projects = client.get("/api/projects").json()
    if isinstance(projects, list):
        for project in projects:
            if project.get("task_statuses") == current:
                return project["id"]
    created = client.post("/api/projects", json={"name": "Test project"})
    return created.json()["id"]


def create_task(client: TestClient, payload: dict, **kwargs):
    data = dict(payload) if isinstance(payload, dict) else payload
    if isinstance(data, dict) and "project_id" not in data:
        data["project_id"] = _project_for_current_statuses(client)
    return client.post("/api/tasks", json=data, **kwargs)
