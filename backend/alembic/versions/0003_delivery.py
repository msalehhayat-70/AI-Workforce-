"""delivery: approvals aur email/webhook delivery

Revision ID: 0003_delivery
Revises: 0002_attempt_base
"""
from pathlib import Path

from alembic import op

from app.db.sqlfile import split_statements

revision = "0003_delivery"
down_revision = "0002_attempt_base"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def _run(filename: str) -> None:
    bind = op.get_bind()
    for statement in split_statements((SQL_DIR / filename).read_text(encoding="utf-8")):
        bind.exec_driver_sql(statement)


def upgrade() -> None:
    _run("0003_delivery_up.sql")


def downgrade() -> None:
    _run("0003_delivery_down.sql")
