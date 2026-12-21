"""Project commands and task project flags."""

import json

from fakes.base import BaseFake

from agentic_cli import cli
from agentic_cli.commands import projects, tasks


def test_project_commands_emit_text(text_format, fake_client):
    assert "p1" in projects.project_list()
    assert "Atlas" in projects.project_get("p1")
    assert "created p2" in projects.project_create("New", "desc")
    assert "updated p1" in projects.project_update("p1", name="Renamed")
    assert "deleted p1" in projects.project_delete("p1")


def test_project_defaults_are_forwarded_and_clearable(text_format, monkeypatch):
    calls: dict = {}

    class Recorder(BaseFake):
        def create_project(self, **fields):
            calls["create"] = fields
            return {"id": "p1", "name": fields["name"]}

        def update_project(self, project_id, **fields):
            calls["update"] = fields
            return {"id": project_id, "name": "Atlas", "task_count": 0}

    monkeypatch.setattr(cli.runtime, "_client", Recorder)
    projects.project_create("Atlas", harness_id="h1", model="p/m")
    projects.project_update("p1", clear_harness_id=True, clear_model=True)
    assert calls["create"]["harness_id"] == "h1"
    assert calls["create"]["model"] == "p/m"
    assert calls["update"] == {"harness_id": None, "model": None}


def test_project_repositories_are_forwarded(text_format, monkeypatch):
    calls: dict = {}

    class Recorder(BaseFake):
        def create_project(self, **fields):
            calls["create"] = fields
            return {"id": "p1", "name": fields["name"], "repository_ids": fields.get("repository_ids") or []}

        def update_project(self, project_id, **fields):
            calls["update"] = fields
            return {"id": project_id, "name": "Atlas", "repository_ids": fields.get("repository_ids") or []}

    monkeypatch.setattr(cli.runtime, "_client", Recorder)
    projects.project_create("Atlas", repository_ids=["r1", "r2"])
    assert calls["create"]["repository_ids"] == ["r1", "r2"]
    projects.project_update("p1", repository_ids=["r2"])
    assert calls["update"] == {"repository_ids": ["r2"]}
    projects.project_update("p1", clear_repository_ids=True)
    assert calls["update"] == {"repository_ids": []}


def test_project_task_statuses_are_parsed_from_json(text_format, monkeypatch):
    calls: dict = {}

    class Recorder(BaseFake):
        def update_project(self, project_id, **fields):
            calls["update"] = fields
            return {"id": project_id, "name": "Atlas", "task_count": 0}

    monkeypatch.setattr(cli.runtime, "_client", Recorder)
    rows = [{"value": "ready", "label": "Ready", "closed": False}]
    projects.project_update("p1", task_statuses=json.dumps(rows))
    assert calls["update"]["task_statuses"] == rows
    assert projects.project_update("p1", task_statuses="not json") == 1


def test_task_project_flags_are_forwarded(text_format, monkeypatch):
    calls: dict = {}

    class Recorder(BaseFake):
        def list_tasks(self, **fields):
            calls["list"] = fields
            return []

        def create_task(self, **fields):
            calls["create"] = fields
            return {"id": "t1", "title": fields["title"]}

        def update_task(self, task_id, **fields):
            calls["update"] = fields
            return {"id": task_id, "status": "open", "priority": 1, "title": "T"}

        def set_task_project(self, task_id, project_id):
            calls["clear"] = (task_id, project_id)
            return {"id": task_id, "status": "open", "priority": 1, "title": "T"}

    monkeypatch.setattr(cli.runtime, "_client", Recorder)
    tasks.task_list(project="p1")
    tasks.task_create(title="T", project="p1")
    tasks.task_update("t1", clear_project=True)
    assert calls["list"]["project_id"] == "p1"
    assert calls["create"]["project_id"] == "p1"
    assert calls["clear"] == ("t1", None)
