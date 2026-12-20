"""Configurable task statuses: validation, settings, and the stack/process rules."""

from __future__ import annotations

import json

import pytest
from _task_helpers import create_task
from fastapi.testclient import TestClient
from sqlmodel import Session

from agentic.db import engine
from agentic.main import app
from agentic.models.system import Setting
from agentic.process_flow import ARCHIVED, BACKLOG, IN_PROGRESS, stage_for_status
from agentic.settings_store import env_defaults
from agentic.task_statuses import (
    DEFAULT_TASK_STATUSES,
    default_status_value,
    parse_task_statuses,
)


def _clear_status_setting() -> None:
    with Session(engine) as session:
        row = session.get(Setting, "task_statuses")
        if row is not None:
            session.delete(row)
            session.commit()


def _custom_statuses() -> list[dict[str, object]]:
    return [
        *[dict(status) for status in DEFAULT_TASK_STATUSES],
        {"value": "deployed", "label": "Deployed", "emoji": "🚀", "closed": False},
    ]


def _save_statuses(client: TestClient, statuses: list[dict[str, object]]) -> None:
    response = client.patch("/api/settings", json={"task_statuses": json.dumps(statuses)})
    assert response.status_code == 200, response.text


def test_parse_task_statuses_accepts_a_custom_list():
    statuses = parse_task_statuses(
        json.dumps(
            [
                {"value": "backlog", "label": "Backlog", "emoji": "📥", "closed": False},
                {"value": "done", "label": "Finished", "emoji": "✅", "closed": True},
                {"value": "archived", "label": "Archived", "emoji": "📦", "closed": True},
            ]
        )
    )
    assert [status["value"] for status in statuses] == ["backlog", "done", "archived"]
    assert statuses[0]["closed"] is False
    assert default_status_value(statuses) == "backlog"


@pytest.mark.parametrize(
    "rows, message",
    [
        ([], "done, archived must stay"),
        ([{"value": "open", "label": "Open"}], "done, archived must stay"),
        (
            [
                {"value": "done", "label": "Done", "closed": True},
                {"value": "archived", "label": "Archived", "closed": True},
            ],
            "at least one in-flight status",
        ),
        (
            [
                {"value": "open", "label": "Open"},
                {"value": "open", "label": "Again"},
                {"value": "done", "label": "Done", "closed": True},
                {"value": "archived", "label": "Archived", "closed": True},
            ],
            "duplicate status value",
        ),
        (
            [
                {"value": "Bad Value", "label": "Bad"},
                {"value": "done", "label": "Done", "closed": True},
                {"value": "archived", "label": "Archived", "closed": True},
            ],
            "invalid status value",
        ),
        (
            [
                {"value": "open", "label": ""},
                {"value": "done", "label": "Done", "closed": True},
                {"value": "archived", "label": "Archived", "closed": True},
            ],
            "needs a label",
        ),
    ],
)
def test_parse_task_statuses_rejects_invalid_lists(rows, message):
    with pytest.raises(ValueError, match=message):
        parse_task_statuses(json.dumps(rows))


def test_settings_default_status_list_is_exposed():
    defaults = json.loads(env_defaults()["task_statuses"])
    assert defaults == DEFAULT_TASK_STATUSES
    with TestClient(app) as client:
        effective = client.get("/api/settings").json()["effective"]
        assert json.loads(effective["task_statuses"]) == DEFAULT_TASK_STATUSES


def test_custom_status_round_trip_and_removal_guard():
    _clear_status_setting()
    task_id: str | None = None
    try:
        with TestClient(app) as client:
            statuses = _custom_statuses()
            _save_statuses(client, statuses)

            created = create_task(client, {"title": "Deploy the release", "status": "deployed"})
            assert created.status_code == 201, created.text
            task_id = created.json()["id"]
            assert created.json()["status"] == "deployed"
            assert client.get("/api/tasks", params={"status": "deployed"}).json()[0]["id"] == task_id

            project_id = created.json()["project_id"]
            rejected = client.patch(
                f"/api/projects/{project_id}",
                json={"task_statuses": [s for s in statuses if s["value"] != "deployed"]},
            )
            assert rejected.status_code == 422
            assert "still in use" in rejected.json()["detail"]

            unknown = create_task(client, {"title": "Nope", "status": "not_a_status"})
            assert unknown.status_code == 422

            assert client.delete(f"/api/tasks/{task_id}").status_code == 204
            task_id = None
            removed = client.patch(
                f"/api/projects/{project_id}",
                json={"task_statuses": [s for s in statuses if s["value"] != "deployed"]},
            )
            assert removed.status_code == 200, removed.text
    finally:
        if task_id is not None:
            with TestClient(app) as client:
                client.delete(f"/api/tasks/{task_id}")
        _clear_status_setting()


def test_waiting_on_a_custom_status_marks_blocked_on_human():
    _clear_status_setting()
    task_id: str | None = None
    person_id = ""
    try:
        with TestClient(app) as client:
            _save_statuses(client, _custom_statuses())
            person = client.post("/api/people", json={"name": "Ada"}).json()
            person_id = person["id"]
            task = create_task(client, {"title": "Waiting", "status": "deployed"}).json()
            task_id = task["id"]
            updated = client.patch(f"/api/tasks/{task_id}", json={"waiting_on_person_id": person["id"]}).json()
            assert updated["status"] == "blocked_on_human"
    finally:
        with TestClient(app) as client:
            if task_id is not None:
                client.delete(f"/api/tasks/{task_id}")
            if person_id:
                client.delete(f"/api/people/{person_id}")
        _clear_status_setting()


def test_custom_closed_status_leaves_the_stack():
    _clear_status_setting()
    task_id: str | None = None
    try:
        with TestClient(app) as client:
            statuses = _custom_statuses()
            _save_statuses(client, statuses)
            created = create_task(client, {"title": "Ship it", "status": "deployed"}).json()
            task_id = created["id"]
            titles = {entry["task"]["title"] for entry in client.get("/api/stack").json()}
            assert "Ship it" in titles

            closed = [{**status, "closed": True} if status["value"] == "deployed" else status for status in statuses]
            closed_project = client.patch(f"/api/projects/{created['project_id']}", json={"task_statuses": closed})
            assert closed_project.status_code == 200, closed_project.text
            titles = {entry["task"]["title"] for entry in client.get("/api/stack").json()}
            assert "Ship it" not in titles
    finally:
        if task_id is not None:
            with TestClient(app) as client:
                client.delete(f"/api/tasks/{task_id}")
        _clear_status_setting()


def test_custom_status_maps_onto_the_process_line():
    statuses: list[dict[str, object]] = [
        {"value": "deployed", "label": "Deployed", "closed": False},
        {"value": "dropped", "label": "Dropped", "closed": True},
        {"value": "done", "label": "Done", "closed": True},
        {"value": "archived", "label": "Archived", "closed": True},
    ]
    assert stage_for_status("deployed", statuses) == IN_PROGRESS
    assert stage_for_status("dropped", statuses) == ARCHIVED
    assert stage_for_status("unknown", statuses) == BACKLOG
    reopened: list[dict[str, object]] = [
        {"value": "cancelled", "label": "Cancelled", "closed": False},
        *statuses,
    ]
    assert stage_for_status("cancelled", reopened) == IN_PROGRESS
    assert stage_for_status("cancelled", statuses) == ARCHIVED


def test_removing_open_falls_back_to_the_first_in_flight_status():
    statuses = parse_task_statuses(
        json.dumps(
            [
                {"value": "ready", "label": "Ready", "emoji": "🟢", "closed": False},
                {"value": "done", "label": "Done", "closed": True},
                {"value": "archived", "label": "Archived", "closed": True},
            ]
        )
    )
    assert default_status_value(statuses) == "ready"


def test_tasks_keep_their_status_when_the_label_changes():
    _clear_status_setting()
    try:
        with TestClient(app) as client:
            statuses = _custom_statuses()
            _save_statuses(client, statuses)
            task = create_task(client, {"title": "Rename me", "status": "deployed"}).json()

            renamed = [{**s, "label": "Shipped"} if s["value"] == "deployed" else s for s in statuses]
            updated = client.patch(f"/api/projects/{task['project_id']}", json={"task_statuses": renamed})
            assert updated.status_code == 200, updated.text
            assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "deployed"
            labels = {s["value"]: s["label"] for s in updated.json()["task_statuses"]}
            assert labels["deployed"] == "Shipped"
            client.delete(f"/api/tasks/{task['id']}")
    finally:
        _clear_status_setting()
