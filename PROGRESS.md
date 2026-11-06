# Progress
- [x] 0 Scaffold (uv)
- [x] 1 Config / DB / errors / health
- [x] 2 Models + migration
- [x] 3 Auth
- [x] 4 Profile + reference data
- [x] 5 Reports CRUD
- [ ] 6 Search / filter / pagination
- [ ] 7 Image upload
- [ ] 8 Status transitions
- [ ] 9 Claims + handover
- [ ] 10 Notifications
- [ ] 11 Flags / moderation / audit
- [ ] 12 Hardening
- [ ] 13 Test completion
- [ ] 14 API docs / Flutter handoff
- [ ] 15 Docs / Docker / demo

## Decisions
- Initialized uv project with Python 3.12 (`tool.uv.package = false`) for standalone app structure.
- Configured PostgreSQL 16 container with automatic `lostfound_test` database creation via `/docker-entrypoint-initdb.d/init-test-db.sh`.
- Set up directory skeleton with `app/` modules, `tests/`, `uploads/`, and ruff/pytest configurations.
- Implemented environment-backed settings, sync SQLAlchemy session wiring, standardized errors, CORS-enabled app factory, and `GET /api/v1/health`.
- Added health/404 tests and DB cleanup fixtures that only truncate existing tables; no schema creation is performed.

## Manual developer steps pending

- [ ] Generate and review the initial migration with `uv run alembic revision --autogenerate -m "create users table"`.
- [ ] Apply the reviewed migration with `uv run alembic upgrade head`.

Chunks 2-5 are implemented on `feature/chunks-2-3-4-5`. The initial Alembic
revision still requires developer review and manual execution against the
configured database.
