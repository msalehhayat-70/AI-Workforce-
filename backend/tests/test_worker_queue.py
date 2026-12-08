"""Queue + worker ke end-to-end tests asal Postgres par, lekin ALAG test database par.

Queue poori tables par chalti hai (sab users ke tasks), isliye ye tests aap ke dev database par kabhi nahi chalte:
unki tasks ko worker utha leta. `AIW_TEST_DATABASE_URL` set na ho to skip. Setup: docs/SETUP_GUIDE.md ("Worker tests").
Test database har test se pehle TRUNCATE hota hai, is mein kuch zaroori nahi rakhna."""
import os
import threading
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from app.worker.handlers import DEMO_STEPS, make_demo_handler
from app.worker.queue import DbQueue
from app.worker.runner import Worker

MAX_ATTEMPTS = 3
TEST_URL = os.environ.get("AIW_TEST_DATABASE_URL")
_engine = create_engine(TEST_URL) if TEST_URL else None


def get_engine():
    return _engine


@pytest.fixture(scope="module", autouse=True)
def _require_test_db():
    if _engine is None:
        pytest.skip("AIW_TEST_DATABASE_URL set nahi (alag test database chahiye, dev database par ye tests nahi chalte)")
    try:
        with _engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM tasks LIMIT 1"))
    except SQLAlchemyError:
        pytest.skip("Test database ya uski migration maujood nahi (alembic upgrade head us par chalayein)")


@pytest.fixture()
def user_id():
    with _engine.begin() as conn:
        conn.execute(text("TRUNCATE users, tasks CASCADE"))  # sirf TEST database
        uid = conn.execute(
            text("INSERT INTO users(email, password_hash, name) VALUES (:e, 'x', 'T') RETURNING id"),
            {"e": f"test-{uuid.uuid4().hex}@example.com"},
        ).scalar_one()
    return uid


def queue(lease=60):
    return DbQueue(sessionmaker(bind=_engine, expire_on_commit=False), max_attempts=MAX_ATTEMPTS, lease_seconds=lease)


def add_tasks(user_id, n):
    with get_engine().begin() as conn:
        return [
            conn.execute(
                text("INSERT INTO tasks(user_id, title, request) VALUES (:u, :t, 'request text here') RETURNING id"),
                {"u": user_id, "t": f"t{i}"},
            ).scalar_one()
            for i in range(n)
        ]


def row(task_id):
    with get_engine().connect() as conn:
        return conn.execute(text("SELECT status, attempts, result, locked_until FROM tasks WHERE id = :i"), {"i": task_id}).one()


def event_types(task_id):
    with get_engine().connect() as conn:
        return conn.execute(text("SELECT type FROM events WHERE task_id = :i ORDER BY id"), {"i": task_id}).scalars().all()


def test_parallel_workers_never_claim_the_same_task(user_id):
    ids = {str(i) for i in add_tasks(user_id, 40)}
    claimed: list[str] = []
    lock = threading.Lock()

    def work():
        q = queue()
        while (c := q.claim_next()) is not None:
            with lock:
                claimed.append(c.id)

    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    mine = [c for c in claimed if c in ids]
    assert len(mine) == len(set(mine)) == 40


def test_worker_runs_demo_task_to_completion_with_events(user_id):
    (task_id,) = add_tasks(user_id, 1)
    w = Worker(queue(), make_demo_handler(0), max_attempts=MAX_ATTEMPTS, poll_seconds=0)
    while w.run_once():
        pass
    status, attempts, result, locked_until = row(task_id)
    assert (status, attempts, locked_until) == ("completed", 1, None) and result["demo"] is True
    assert event_types(task_id) == ["task_claimed", "task_started"] + ["task_progress"] * len(DEMO_STEPS) + ["task_completed"]


def test_cancel_during_run_stops_worker_and_keeps_cancelled(user_id):
    (task_id,) = add_tasks(user_id, 1)

    def cancel_then_continue(claim, ctx):
        ctx.checkpoint("first step")
        with get_engine().begin() as conn:  # user ne task cancel kiya (cancel_task jaisa UPDATE)
            conn.execute(text("UPDATE tasks SET status = 'cancelled', completed_at = now(), locked_until = NULL WHERE id = :i"), {"i": task_id})
        ctx.checkpoint("second step")  # yahan TaskAborted uthna chahiye
        return {"should": "never be stored"}

    Worker(queue(), cancel_then_continue, max_attempts=MAX_ATTEMPTS, poll_seconds=0).run_once()
    status, _, result, _ = row(task_id)
    assert status == "cancelled" and result is None
    assert "task_completed" not in event_types(task_id)


def test_failing_handler_is_retried_then_failed(user_id):
    (task_id,) = add_tasks(user_id, 1)

    def boom(claim, ctx):
        raise RuntimeError("internal detail must not reach the user")

    w = Worker(queue(), boom, max_attempts=MAX_ATTEMPTS, poll_seconds=0)
    while w.run_once():
        pass
    status, attempts, result, _ = row(task_id)
    assert (status, attempts) == ("failed", MAX_ATTEMPTS) and "internal detail" not in str(result)
    assert event_types(task_id).count("task_retry_scheduled") == MAX_ATTEMPTS - 1


def test_dead_worker_task_is_recovered_after_lease_expires(user_id):
    (task_id,) = add_tasks(user_id, 1)
    dead = queue(lease=60).claim_next()  # worker claim kar ke mar gaya
    assert dead is not None and dead.id == str(task_id)
    assert queue().claim_next() is None  # lease abhi zinda hai
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE tasks SET locked_until = now() - interval '1 second' WHERE id = :i"), {"i": task_id})
    w = Worker(queue(), make_demo_handler(0), max_attempts=MAX_ATTEMPTS, poll_seconds=0)
    assert w.run_once() is True
    assert row(task_id).status == "completed" and row(task_id).attempts == 2
    assert queue().complete(dead, {"late": True}) is False  # purane worker ka late result reject
