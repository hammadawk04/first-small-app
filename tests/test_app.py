import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.logging_config import JsonFormatter
from app.main import app, store


@pytest.fixture
def client():
    store.clear()
    with TestClient(app) as c:
        yield c


def test_health_returns_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["service"] == "todo-api"


def test_create_list_and_filter_todos(client):
    r = client.post("/todos", json={"title": "Write Dockerfile"})
    assert r.status_code == 201
    todo = r.json()
    assert todo["id"] == 1 and todo["done"] is False

    client.post("/todos", json={"title": "Write pipeline"})
    assert len(client.get("/todos").json()) == 2

    client.patch(f"/todos/{todo['id']}", json={"done": True})
    done = client.get("/todos", params={"done": "true"}).json()
    assert [t["title"] for t in done] == ["Write Dockerfile"]


def test_delete_todo_and_missing_todo_returns_404(client):
    todo = client.post("/todos", json={"title": "temp"}).json()
    assert client.delete(f"/todos/{todo['id']}").status_code == 204
    assert client.delete(f"/todos/{todo['id']}").status_code == 404
    assert client.patch("/todos/999", json={"done": True}).status_code == 404


def test_empty_title_is_rejected(client):
    assert client.post("/todos", json={"title": ""}).status_code == 422


def test_simulated_failure_returns_500(client, monkeypatch):
    monkeypatch.setattr(settings, "failure_rate", 1.0)
    r = client.post("/todos", json={"title": "will fail"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error"}


def test_metrics_endpoint_exposes_request_counter(client):
    client.get("/todos")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert 'http_requests_total{method="GET",path="/todos",status="200"}' in r.text
    assert "http_request_duration_seconds_bucket" in r.text
    assert "todo_items" in r.text


def test_logs_are_json_with_level_and_extra_fields():
    record = logging.LogRecord("todo_api", logging.WARNING, __file__, 1, "hello", (), None)
    record.todo_id = 42
    line = json.loads(JsonFormatter().format(record))
    assert line["level"] == "warning"
    assert line["message"] == "hello"
    assert line["todo_id"] == 42
    assert "student" in line
