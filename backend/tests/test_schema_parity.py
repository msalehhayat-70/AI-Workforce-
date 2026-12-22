"""models.py aur migration SQL ka table/column parity. Sirf standard library; database ki zaroorat nahi."""
import ast
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SQL = (BACKEND / "alembic" / "sql" / "0001_initial_up.sql").read_text()
LATER = [p.read_text() for p in sorted((BACKEND / "alembic" / "sql").glob("000[2-9]_*_up.sql"))]  # 0002+: ALTER TABLE ... ADD COLUMN
MODELS = (BACKEND / "app" / "db" / "models.py").read_text()

_NOT_COLUMNS = ("CONSTRAINT", "PRIMARY", "UNIQUE", "CHECK", "FOREIGN")


def sql_tables() -> dict[str, set[str]]:
    tables: dict[str, set[str]] = {}
    for name, body in re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", SQL, re.S):
        cols = set()
        for line in body.splitlines():
            first = line.strip().split(" ")[0] if line.strip() else ""
            if first and first.upper() not in _NOT_COLUMNS:
                cols.add(first)
        tables[name] = cols
    for sql in LATER:
        for table, column in re.findall(r"ALTER TABLE (\w+)\s+ADD COLUMN (?:IF NOT EXISTS )?(\w+)", sql):
            tables[table].add(column)
    return tables


def model_tables() -> dict[str, set[str]]:
    tables: dict[str, set[str]] = {}
    for cls in [n for n in ast.parse(MODELS).body if isinstance(n, ast.ClassDef)]:
        tablename = None
        cols = set()
        for item in cls.body:
            if isinstance(item, ast.Assign) and any(getattr(t, "id", "") == "__tablename__" for t in item.targets):
                tablename = item.value.value
            if isinstance(item, ast.AnnAssign) and ast.unparse(item.annotation).startswith("Mapped"):
                cols.add(item.target.id)
        if tablename:
            tables[tablename] = cols
    return tables


def test_same_tables():
    assert set(sql_tables()) == set(model_tables())
    assert len(sql_tables()) == 12


def test_same_columns_per_table():
    sql, models = sql_tables(), model_tables()
    for table in sql:
        assert sql[table] == models[table], f"{table}: sql={sorted(sql[table])} models={sorted(models[table])}"
