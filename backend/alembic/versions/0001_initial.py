"""initial schema

Revision ID: 0001_initial
Revises:
"""
from pathlib import Path

from alembic import op

from app.db.sqlfile import split_statements

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def _run(filename: str) -> None:
    bind = op.get_bind()
    for statement in split_statements((SQL_DIR / filename).read_text(encoding="utf-8")):
        bind.exec_driver_sql(statement)


def upgrade() -> None:
    _run("0001_initial_up.sql")


def downgrade() -> None:
    _run("0001_initial_down.sql")
