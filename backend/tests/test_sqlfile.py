from pathlib import Path

from app.db.sqlfile import split_statements

SQL_DIR = Path(__file__).resolve().parent.parent / "alembic" / "sql"


def test_splits_and_skips_comments():
    sql = "-- comment; with semicolon\nCREATE TABLE a (id int);\n\n-- another\nDROP TABLE b;\n"
    assert split_statements(sql) == ["CREATE TABLE a (id int)", "DROP TABLE b"]


def test_empty_input():
    assert split_statements("") == []
    assert split_statements("-- only comment\n") == []


def test_migration_files_split_into_expected_counts():
    assert len(split_statements((SQL_DIR / "0001_initial_up.sql").read_text())) == 25
    assert len(split_statements((SQL_DIR / "0001_initial_down.sql").read_text())) == 12


def test_no_statement_contains_semicolon_or_comment_marker():
    for name in ("0001_initial_up.sql", "0001_initial_down.sql"):
        for stmt in split_statements((SQL_DIR / name).read_text()):
            assert ";" not in stmt
            assert not stmt.startswith("--")
