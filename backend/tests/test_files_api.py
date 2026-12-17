"""CSV upload + task attach ke end-to-end tests. Asal Postgres chahiye (docker compose up -d db + alembic upgrade head).
Database na mile to skip. Upload folder har test ka apna tmp_path hai."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.main import create_app

PASSWORD = "correct horse battery"
AUTH, FILES, TASKS = "/api/v1/auth", "/api/v1/files", "/api/v1/tasks"
REQUEST = "Analyse my sales file and write a short summary."
CSV = "date,region,units\n2026-01-01,North,10\n2026-01-02,South,5\n2026-02-01,North,7\n"


@pytest.fixture(scope="module", autouse=True)
def _require_db():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM files LIMIT 1"))
    except SQLAlchemyError:
        pytest.skip("Postgres ya migration maujood nahi (docker compose up -d db; alembic upgrade head)")


@pytest.fixture()
def made_emails():
    emails: list[str] = []
    yield emails
    with get_engine().begin() as conn:
        for e in emails:
            conn.execute(text("DELETE FROM users WHERE lower(email) = :e"), {"e": e})  # files bhi CASCADE se jati hain


@pytest.fixture()
def app(tmp_path):
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(upload_dir=str(tmp_path / "up"), max_unattached_files=3)
    return app


def make_user(app, made_emails) -> dict[str, str]:
    email = f"test-{uuid.uuid4().hex}@example.com"
    made_emails.append(email)
    c = TestClient(app)
    assert c.post(f"{AUTH}/register", json={"email": email, "password": PASSWORD, "name": "T"}).status_code == 201
    token = c.post(f"{AUTH}/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client(app):
    return TestClient(app)


@pytest.fixture()
def alice(app, made_emails):
    return make_user(app, made_emails)


@pytest.fixture()
def bob(app, made_emails):
    return make_user(app, made_emails)


def upload(client, headers, name="sales.csv", content=CSV):
    return client.post(FILES, json={"filename": name, "content": content}, headers=headers)


def test_upload_returns_a_summary_and_stores_the_file(client, alice, tmp_path):
    r = upload(client, alice)
    assert r.status_code == 201
    body = r.json()
    assert body["filename"] == "sales.csv" and body["rows"] == 3 and body["size_bytes"] == len(CSV)
    assert [c["type"] for c in body["columns"]] == ["date", "text", "number"]
    assert "path" not in body
    assert [p.name for p in (tmp_path / "up").iterdir()] == [f"{body['id']}.csv"]  # naam server ka banaya hua


def test_upload_needs_login(client):
    assert client.post(FILES, json={"filename": "a.csv", "content": CSV}).status_code == 401


@pytest.mark.parametrize("name", ["data.xlsx", "data.csv.exe", "notes"])
def test_only_csv_is_accepted(client, alice, name):
    r = upload(client, alice, name)
    assert r.status_code == 415 and r.json()["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"


def test_unreadable_csv_is_rejected_with_a_reason_and_nothing_is_stored(client, alice, tmp_path):
    r = upload(client, alice, content="onlyheader\n")
    assert r.status_code == 422 and r.json()["error"]["code"] == "FILE_INVALID"
    assert not (tmp_path / "up").exists() or not list((tmp_path / "up").iterdir())


def test_path_in_filename_is_not_used(client, alice, tmp_path):
    r = upload(client, alice, name="../../evil.csv")
    assert r.status_code == 201 and r.json()["filename"] == "evil.csv"


def test_too_many_unattached_files(client, alice):
    for _ in range(3):
        assert upload(client, alice).status_code == 201
    r = upload(client, alice)
    assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_FILES"


def test_delete_unattached_file(client, alice, tmp_path):
    fid = upload(client, alice).json()["id"]
    assert client.delete(f"{FILES}/{fid}", headers=alice).status_code == 204
    assert not list((tmp_path / "up").iterdir())
    assert client.delete(f"{FILES}/{fid}", headers=alice).status_code == 404


def test_other_users_file_is_404_for_delete_and_task_create(client, alice, bob):
    fid = upload(client, alice).json()["id"]
    assert client.delete(f"{FILES}/{fid}", headers=bob).status_code == 404
    r = client.post(TASKS, json={"request": REQUEST, "file_id": fid}, headers=bob)
    assert r.status_code == 404 and r.json()["error"]["code"] == "FILE_NOT_FOUND"
    assert client.get(TASKS, headers=bob).json()["total"] == 0  # task bhi nahi bana


def test_task_with_file_shows_the_attachment(client, alice):
    fid = upload(client, alice).json()["id"]
    created = client.post(TASKS, json={"request": REQUEST, "file_id": fid}, headers=alice)
    assert created.status_code == 202
    detail = client.get(f"{TASKS}/{created.json()['id']}", headers=alice).json()
    assert detail["file"] == {"id": fid, "filename": "sales.csv", "size_bytes": len(CSV)}


def test_task_without_file_has_no_attachment(client, alice):
    created = client.post(TASKS, json={"request": REQUEST}, headers=alice).json()
    assert client.get(f"{TASKS}/{created['id']}", headers=alice).json()["file"] is None


def test_a_file_cannot_be_used_by_a_second_task_or_deleted_while_attached(client, alice):
    fid = upload(client, alice).json()["id"]
    assert client.post(TASKS, json={"request": REQUEST, "file_id": fid}, headers=alice).status_code == 202
    again = client.post(TASKS, json={"request": REQUEST, "file_id": fid}, headers=alice)
    assert again.status_code == 409 and again.json()["error"]["code"] == "FILE_IN_USE"
    assert client.delete(f"{FILES}/{fid}", headers=alice).status_code == 409
    assert client.get(TASKS, headers=alice).json()["total"] == 1  # doosra task roll back hua


def test_unknown_file_id_is_404(client, alice):
    r = client.post(TASKS, json={"request": REQUEST, "file_id": str(uuid.uuid4())}, headers=alice)
    assert r.status_code == 404
