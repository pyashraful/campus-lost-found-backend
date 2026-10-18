# Progress
- [x] 0 Scaffold (uv)
- [ ] 1 Config / DB / errors / health
- [ ] 2 Models + migration
- [ ] 3 Auth
- [ ] 4 Profile + reference data
- [ ] 5 Reports CRUD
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
- Set up directory skeleton with `app/` modules, `alembic`, `tests/`, `uploads/`, and ruff/pytest configurations.

