# Changelog

## [0.3.0] - 2026-12-03
### Added
- `docker-compose.yml`: Postgres 16 (sirf localhost par)
- 12 tables ka schema: `backend/alembic/sql/0001_initial_up.sql` / `_down.sql`
- Alembic setup (`alembic.ini`, `env.py`, migration `0001_initial`), SQL-first migration
- SQLAlchemy models (`app/db/models.py`), session (`app/db/session.py`), `app/db/sqlfile.py`
- `GET /api/v1/health/db` (database down ho to 503 `DATABASE_UNAVAILABLE`)
- `tests/schema_checks.sql` (17 behavioural checks), `test_sqlfile.py`, `test_schema_parity.py`
- Case-insensitive unique email (`lower(email)` index) aur queue ke liye partial index `ix_tasks_queue`

### Changed
- `test_health.py`: version ab settings se compare hota hai (hard-coded nahi)
- requirements: sqlalchemy, alembic, psycopg[binary]

### Test status
- Real Postgres 16 par: up, 17 checks, down, up dobara: PASS. Checks ko jaan-boojh kar tor kar fail hona bhi verify kiya.
- `test_sqlfile.py` + `test_schema_parity.py` (6 tests) pass; baqi Python (SQLAlchemy models, Alembic run, health tests) **local par chalana baqi** (sandbox mein fastapi/sqlalchemy/alembic installed nahi).

## [0.2.0] - 2026-12-02
### Added
- backend: FastAPI app factory, settings (`AIW_*` env), JSON logging with request id
- Unified error format `{"error": {code, message, request_id}}`
- `GET /api/v1/health`, request-id middleware, CORS
- pytest tests (8) for health, request id, error format

### Fixed
- Request-id validation now uses `fullmatch` (trailing newline was accepted by `$`)

### Pending
- FastAPI tests ab tak **chalay nahi gaye** (sandbox mein fastapi installed nahi tha). Local par `pytest` chalana baqi hai.

## [0.1.0] - 2026-12-01
### Added
- Architecture, agent workflows, database schema, API plan
- Project structure, roadmap, setup guide, README, .gitignore

### Pending
- Architecture approval
- Application code (Day 2 se)
