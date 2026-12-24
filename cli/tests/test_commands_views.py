"""Task view commands and client calls."""

from fakes.base import BaseFake

from agentic_cli import cli
from agentic_cli.commands import views


def test_view_commands_emit_text(text_format, monkeypatch):
    calls: dict = {}

    class Recorder(BaseFake):
        def list_task_views(self):
            return [{"id": "v1", "name": "Mine"}]

        def get_task_view(self, view_id):
            return {"id": view_id, "name": "Mine", "config": {}}

        def create_task_view(self, name, config=None):
            calls["create"] = (name, config)
            return {"id": "v2", "name": name, "config": config or {}}

        def update_task_view(self, view_id, *, name=None, config=None):
            calls["update"] = (view_id, name, config)
            return {"id": view_id, "name": name or "Mine", "config": config or {}}

        def delete_task_view(self, view_id):
            calls["delete"] = view_id

    monkeypatch.setattr(cli.runtime, "_client", Recorder)
    assert "v1" in views.view_list()
    assert "Mine" in views.view_get("v1")
    assert "created v2" in views.view_create("Urgent", config='{"group_by": "priority"}')
    assert calls["create"] == ("Urgent", {"group_by": "priority"})
    assert "updated v1" in views.view_update("v1", name="Renamed", config='{"sort_by": "title"}')
    assert calls["update"] == ("v1", "Renamed", {"sort_by": "title"})
    assert "deleted v1" in views.view_delete("v1")
    assert calls["delete"] == "v1"
    assert views.view_create("Bad", config="not json") == 1
    assert views.view_update("v1", config="[]") == 1


def test_client_task_view_methods():
    import httpx

    from agentic_cli.client import AgenticClient

    seen: list[tuple[str, str, bytes | None]] = []

    def handler(request):
        seen.append((request.method, request.url.path, request.content or None))
        return httpx.Response(200, json={"id": "v1", "name": "Mine"})

    client = AgenticClient("http://test.local", transport=httpx.MockTransport(handler))
    client.list_task_views()
    client.get_task_view("v1")
    client.create_task_view("Mine", {"group_by": "project"})
    client.update_task_view("v1", name="Renamed")
    client.delete_task_view("v1")
    assert seen == [
        ("GET", "/api/task-views", None),
        ("GET", "/api/task-views/v1", None),
        ("POST", "/api/task-views", b'{"name":"Mine","config":{"group_by":"project"}}'),
        ("PATCH", "/api/task-views/v1", b'{"name":"Renamed"}'),
        ("DELETE", "/api/task-views/v1", None),
    ]
