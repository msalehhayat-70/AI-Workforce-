# Changelog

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
