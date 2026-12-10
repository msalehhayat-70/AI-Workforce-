"""Task API ke end-to-end tests. Asal Postgres chahiye (docker compose up -d db + alembic upgrade head).
Database na mile to skip. Har test apne unique users banata hai aur end par saaf kar deta hai (tasks CASCADE se jate hain)."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.main import create_app

PASSWORD = "correct horse battery"
AUTH = "/api/v1/auth"
TASKS = "/api/v1/tasks"
REQUEST = "Research the top three competitors and summarise their pricing."


@pytest.fixture(scope="module", autouse=True)
def _require_db():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM tasks LIMIT 1"))
    except SQLAlchemyError:
        pytest.skip("Postgres ya migration maujood nahi (docker compose up -d db; alembic upgrade head)")


@pytest.fixture()
def made_emails():
    emails: list[str] = []
    yield emails
    with get_engine().begin() as conn:
        for e in emails:
            conn.execute(text("DELETE FROM users WHERE lower(email) = :e"), {"e": e})


@pytest.fixture()
def app():
    return create_app()


def make_user(app, made_emails) -> dict[str, str]:
    """Naya user + alag TestClient; Authorization header wapas."""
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


def create(client, headers, request=REQUEST, **extra):
    return client.post(TASKS, json={"request": request, **extra}, headers=headers)


def test_create_task_returns_202_queued_with_derived_title(client, alice):
    r = create(client, alice)
    assert r.status_code == 202
    t = r.json()
    assert t["status"] == "queued" and t["title"] == REQUEST and t["budget_usd"] == 0.5
    assert t["request"] == REQUEST and t["completed_at"] is None


def test_long_request_gets_shortened_single_line_title(client, alice):
    r = create(client, alice, request="word " * 100)
    assert r.status_code == 202 and len(r.json()["title"]) <= 120 and r.json()["title"].endswith("…")


def test_explicit_title_and_budget_are_kept(client, alice):
    t = create(client, alice, title="  Pricing   study ", budget_usd=2.5).json()
    assert t["title"] == "Pricing study" and t["budget_usd"] == 2.5


@pytest.mark.parametrize(
    "payload",
    [
        {"request": "too short"},
        {"request": "x" * 5001},
        {"request": REQUEST, "budget_usd": 0},
        {"request": REQUEST, "budget_usd": -1},
        {"request": REQUEST, "budget_usd": 20.01},
        {"request": REQUEST, "title": "t" * 121},
        {},
    ],
)
def test_invalid_create_is_422(client, alice, payload):
    r = client.post(TASKS, json=payload, headers=alice)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_create_writes_task_created_event(client, alice):
    task_id = create(client, alice).json()["id"]
    with get_engine().connect() as conn:
        types = conn.execute(text("SELECT type FROM events WHERE task_id = :t"), {"t": task_id}).scalars().all()
    assert types == ["task_created"]


def test_endpoints_require_authentication(client):
    assert client.post(TASKS, json={"request": REQUEST}).status_code == 401
    assert client.get(TASKS).status_code == 401
    assert client.get(f"{TASKS}/{uuid.uuid4()}").status_code == 401
    assert client.post(f"{TASKS}/{uuid.uuid4()}/cancel").status_code == 401


def test_list_shows_only_own_tasks_newest_first(client, alice, bob):
    first = create(client, alice, request="Alice first task here").json()["id"]
    second = create(client, alice, request="Alice second task here").json()["id"]
    create(client, bob, request="Bob secret task here")
    body = client.get(TASKS, headers=alice).json()
    assert body["total"] == 2 and [t["id"] for t in body["items"]] == [second, first]
    assert "Bob" not in str(body)


def test_other_users_task_is_404_for_get_and_cancel(client, alice, bob):
    task_id = create(client, alice).json()["id"]
    for r in (client.get(f"{TASKS}/{task_id}", headers=bob), client.post(f"{TASKS}/{task_id}/cancel", headers=bob)):
        assert r.status_code == 404 and r.json()["error"]["code"] == "TASK_NOT_FOUND"
    assert client.get(f"{TASKS}/{task_id}", headers=alice).json()["status"] == "queued"  # bob ne cancel nahi kiya


def test_unknown_id_is_404_and_bad_id_is_422(client, alice):
    assert client.get(f"{TASKS}/{uuid.uuid4()}", headers=alice).status_code == 404
    assert client.get(f"{TASKS}/not-a-uuid", headers=alice).status_code == 422


def test_get_detail_has_empty_steps_for_now(client, alice):
    task_id = create(client, alice).json()["id"]
    d = client.get(f"{TASKS}/{task_id}", headers=alice).json()
    assert d["id"] == task_id and d["steps"] == [] and d["plan"] is None and d["result"] is None


def test_pagination(client, alice):
    for i in range(5):
        create(client, alice, request=f"Pagination task number {i}")
    p1 = client.get(TASKS, params={"page": 1, "page_size": 2}, headers=alice).json()
    p3 = client.get(TASKS, params={"page": 3, "page_size": 2}, headers=alice).json()
    p9 = client.get(TASKS, params={"page": 9, "page_size": 2}, headers=alice).json()
    assert p1["total"] == 5 and len(p1["items"]) == 2 and len(p3["items"]) == 1 and p9["items"] == []
    assert p1["items"][0]["request"].endswith("4")


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 51}, {"status": "bogus"}, {"q": "x" * 101}])
def test_bad_list_params_are_422(client, alice, params):
    assert client.get(TASKS, params=params, headers=alice).status_code == 422


def test_status_filter_and_cancel(client, alice):
    a = create(client, alice, request="Task that stays queued").json()["id"]
    b = create(client, alice, request="Task that gets cancelled").json()["id"]
    r = client.post(f"{TASKS}/{b}/cancel", headers=alice)
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["completed_at"]
    queued = client.get(TASKS, params={"status": "queued"}, headers=alice).json()
    cancelled = client.get(TASKS, params={"status": "cancelled"}, headers=alice).json()
    assert [t["id"] for t in queued["items"]] == [a] and [t["id"] for t in cancelled["items"]] == [b]


def test_cancel_twice_is_409_and_cancel_event_written_once(client, alice):
    task_id = create(client, alice).json()["id"]
    assert client.post(f"{TASKS}/{task_id}/cancel", headers=alice).status_code == 200
    r = client.post(f"{TASKS}/{task_id}/cancel", headers=alice)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TASK_ALREADY_FINISHED"
    with get_engine().connect() as conn:
        types = conn.execute(text("SELECT type FROM events WHERE task_id = :t ORDER BY id"), {"t": task_id}).scalars().all()
    assert types == ["task_created", "task_cancelled"]


def test_completed_task_cannot_be_cancelled(client, alice):
    task_id = create(client, alice).json()["id"]
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE tasks SET status = 'completed' WHERE id = :t"), {"t": task_id})
    r = client.post(f"{TASKS}/{task_id}/cancel", headers=alice)
    assert r.status_code == 409
    assert client.get(f"{TASKS}/{task_id}", headers=alice).json()["status"] == "completed"


def test_search_matches_title_or_request_and_escapes_wildcards(client, alice):
    create(client, alice, request="Write a blog post about solar panels")
    create(client, alice, request="Audit the SEO of our homepage", title="Homepage audit")
    create(client, alice, request="Discount of 100% on all items please")
    create(client, alice, request="Snake_case naming cleanup for the repo")

    def titles(q):
        return [t["request"] for t in client.get(TASKS, params={"q": q}, headers=alice).json()["items"]]

    assert titles("SOLAR") == ["Write a blog post about solar panels"]  # case-insensitive
    assert titles("homepage") == ["Audit the SEO of our homepage"]  # title ya request, dono mein
    assert len(titles("100%")) == 1  # % literal hai, wildcard nahi
    assert len(titles("%")) == 1
    assert titles("_") == ["Snake_case naming cleanup for the repo"]  # _ bhi literal
    assert titles("nothing-matches-this") == []
    assert len(client.get(TASKS, params={"q": "   "}, headers=alice).json()["items"]) == 4  # khali search = sab


def test_active_task_cap_returns_429_and_frees_up_after_cancel(app, client, alice):
    app.dependency_overrides[get_settings] = lambda: Settings(max_active_tasks_per_user=2)
    try:
        ids = [create(client, alice, request=f"Capped task number {i}").json()["id"] for i in range(2)]
        r = create(client, alice, request="One task too many here")
        assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_ACTIVE_TASKS"
        client.post(f"{TASKS}/{ids[0]}/cancel", headers=alice)  # cancelled active nahi gina jata
        assert create(client, alice, request="Fits after cancelling").status_code == 202
    finally:
        app.dependency_overrides.clear()


def test_detail_shows_ai_usage_summary(client, alice):
    task_id = create(client, alice).json()["id"]
    assert client.get(f"{TASKS}/{task_id}", headers=alice).json()["usage"] == {
        "calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
    with get_engine().begin() as conn:
        for cost, i, o in (("0.001500", 100, 40), ("0.000250", 10, 5)):
            conn.execute(
                text("INSERT INTO llm_usage(task_id, provider, model, input_tokens, output_tokens, cost_usd) "
                     "VALUES (:t, 'fake', 'fake-1', :i, :o, :c)"),
                {"t": task_id, "i": i, "o": o, "c": cost},
            )
    assert client.get(f"{TASKS}/{task_id}", headers=alice).json()["usage"] == {
        "calls": 2, "input_tokens": 110, "output_tokens": 45, "cost_usd": 0.00175}


def test_usage_is_not_visible_through_another_users_task(client, alice, bob):
    task_id = create(client, alice).json()["id"]
    assert client.get(f"{TASKS}/{task_id}", headers=bob).status_code == 404
