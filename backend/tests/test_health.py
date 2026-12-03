import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import AppError
from app.main import create_app


@pytest.fixture()
def client() -> TestClient:
    app = create_app()

    @app.get("/_test/app-error")
    def raise_app_error():
        raise AppError("TASK_NOT_FOUND", "Task nahi mila", 404)

    @app.get("/_test/crash")
    def crash():
        raise RuntimeError("secret internal detail")

    return TestClient(app, raise_server_exceptions=False)


def test_health_ok(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["version"] == get_settings().version


def test_request_id_generated(client):
    r = client.get("/api/v1/health")
    assert len(r.headers["X-Request-ID"]) >= 8


def test_request_id_echoed_when_safe(client):
    r = client.get("/api/v1/health", headers={"X-Request-ID": "abc12345"})
    assert r.headers["X-Request-ID"] == "abc12345"


def test_request_id_replaced_when_unsafe(client):
    r = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert r.headers["X-Request-ID"] != "bad id\nwith newline"


def test_request_id_regex_rejects_trailing_newline():
    from app.main import _SAFE_ID

    assert _SAFE_ID.fullmatch("abc12345")
    assert not _SAFE_ID.fullmatch("abc12345\n")
    assert not _SAFE_ID.fullmatch("short")


def test_unknown_route_uses_error_format(client):
    r = client.get("/api/v1/nope")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["request_id"] == r.headers["X-Request-ID"]


def test_app_error_format(client):
    r = client.get("/_test/app-error")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "TASK_NOT_FOUND"


def test_unexpected_error_hides_details(client):
    r = client.get("/_test/crash")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in r.text
