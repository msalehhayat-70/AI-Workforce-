"""Auth API ke end-to-end tests. Asal Postgres chahiye (docker compose up -d db + alembic upgrade head).
Database na mile to yeh tests skip ho jate hain. Har test apne unique email banata hai aur end par saaf kar deta hai."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.tokens import create_access_token
from app.db.session import get_engine
from app.main import create_app

PASSWORD = "correct horse battery"
BASE = "/api/v1/auth"
COOKIE = "aiw_refresh"


@pytest.fixture(scope="module", autouse=True)
def _require_db():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM users LIMIT 1"))
    except SQLAlchemyError:
        pytest.skip("Postgres ya migration maujood nahi (docker compose up -d db; alembic upgrade head)")


@pytest.fixture()
def client():
    return TestClient(create_app())


@pytest.fixture()
def email():
    value = f"test-{uuid.uuid4().hex}@example.com"
    yield value
    with get_engine().begin() as conn:
        conn.execute(text("DELETE FROM users WHERE lower(email) = :e"), {"e": value})


def register(client, email, password=PASSWORD, name="Test User"):
    return client.post(f"{BASE}/register", json={"email": email, "password": password, "name": name})


def test_register_returns_token_and_sets_httponly_cookie(client, email):
    r = register(client, email)
    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["email"] == email
    assert "password" not in r.text and "password_hash" not in r.text
    set_cookie = r.headers["set-cookie"].lower()
    assert COOKIE in set_cookie and "httponly" in set_cookie and "samesite=lax" in set_cookie
    assert "path=/api/v1/auth" in set_cookie


def test_register_duplicate_email_case_insensitive(client, email):
    assert register(client, email).status_code == 201
    r = register(client, email.upper())
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_TAKEN"


def test_register_validation(client, email):
    assert register(client, email, password="short").status_code == 422
    assert register(client, "not-an-email").status_code == 422
    assert register(client, email, name="   ").status_code == 422


def test_password_is_stored_hashed(client, email):
    register(client, email)
    with get_engine().connect() as conn:
        stored = conn.execute(text("SELECT password_hash FROM users WHERE email = :e"), {"e": email}).scalar_one()
    assert stored != PASSWORD and stored.startswith("$argon2id$")


def test_login_ok(client, email):
    register(client, email)
    r = TestClient(create_app()).post(f"{BASE}/login", json={"email": email.upper(), "password": PASSWORD})
    assert r.status_code == 200 and r.json()["access_token"]


def test_login_wrong_password_and_unknown_email_look_identical(client, email):
    register(client, email)
    wrong = client.post(f"{BASE}/login", json={"email": email, "password": "wrong-password"})
    unknown = client.post(f"{BASE}/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_inactive_user_cannot_login(client, email):
    register(client, email)
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false WHERE email = :e"), {"e": email})
    r = client.post(f"{BASE}/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 401


def test_me_requires_valid_token(client, email):
    token = register(client, email).json()["access_token"]
    ok = client.get(f"{BASE}/me", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200 and ok.json()["email"] == email

    assert client.get(f"{BASE}/me").status_code == 401
    assert client.get(f"{BASE}/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get(f"{BASE}/me").headers["www-authenticate"] == "Bearer"


def test_me_rejects_expired_token(client, email):
    user_id = register(client, email).json()["user"]["id"]
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    token = create_access_token(uuid.UUID(user_id), "user", get_settings().jwt_secret, 15, now=old)
    assert client.get(f"{BASE}/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_refresh_rotates_token(client, email):
    register(client, email)
    first = client.cookies.get(COOKIE)
    r = client.post(f"{BASE}/refresh")
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.cookies.get(COOKIE) not in (None, first)


def test_refresh_without_cookie_is_401(client):
    r = client.post(f"{BASE}/refresh")
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


def test_reused_refresh_token_revokes_whole_session(client, email):
    register(client, email)
    old = client.cookies.get(COOKIE)
    assert client.post(f"{BASE}/refresh").status_code == 200
    newest = client.cookies.get(COOKIE)

    client.cookies.set(COOKIE, old, path=f"{get_settings().api_prefix}/auth")  # purana (chori hua) token
    assert client.post(f"{BASE}/refresh").status_code == 401

    client.cookies.set(COOKIE, newest, path=f"{get_settings().api_prefix}/auth")  # ab naya bhi revoke hona chahiye
    assert client.post(f"{BASE}/refresh").status_code == 401


def test_logout_revokes_refresh_token(client, email):
    register(client, email)
    saved = client.cookies.get(COOKIE)
    assert client.post(f"{BASE}/logout").status_code == 204
    client.cookies.set(COOKIE, saved, path=f"{get_settings().api_prefix}/auth")
    assert client.post(f"{BASE}/refresh").status_code == 401


def test_logout_without_cookie_is_ok(client):
    assert client.post(f"{BASE}/logout").status_code == 204


def test_refresh_token_not_stored_in_plain_text(client, email):
    register(client, email)
    raw = client.cookies.get(COOKIE)
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT token_hash FROM refresh_tokens WHERE token_hash = :r"), {"r": raw}).all()
    assert rows == []
