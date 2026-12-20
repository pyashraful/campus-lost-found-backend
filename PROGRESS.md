# Progress
- [x] 0 Scaffold (uv)
- [x] 1 Config / DB / errors / health
- [x] 2 Models + migration
- [x] 3 Auth
- [x] 4 Profile + reference data
- [x] 5 Reports CRUD
- [x] 6 Search / filter / pagination
- [x] 7 Image upload
- [x] 8 Status transitions
- [x] 9 Claims + handover
- [x] 10 Notifications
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

- [x] Generate and review the initial migration with `uv run alembic revision --autogenerate -m "create users table"`.
- [x] Apply the reviewed migration with `uv run alembic upgrade head`.
- [x] Apply it to the test database too:
  `DATABASE_URL=$TEST_DATABASE_URL uv run alembic upgrade head`

Chunks 2-9 are implemented. Revision `88b573abe6c2` is applied to both
`lostfound` and `lostfound_test`.

### Chunk 10 (Notifications)
- Added `app/api/v1/notifications/` (controllers, schemas, services, models).
  `GET /notifications` (limit/offset, max 50, newest first, `unread_only`,
  returns `unread_count`), `PATCH /notifications/{id}/read`,
  `POST /notifications/read-all`. No schema change: the `notifications` table is
  already in revision `88b573abe6c2`.
- `notify()` only adds to the caller's session, so notifications commit in the
  same transaction as the claim/handover change. Triggers: claim submitted ->
  reporter; approved -> claimant; rejected -> claimant (including claims
  auto-rejected when another is approved); resolved (handover or status
  change) -> reporter + approved claimant. Messages use only the public report
  title, never evidence.
- Another user's notification returns 404 (not 403) so ids are not leaked.
- Added an `api_client` test fixture that routes `get_db` to the test database.
- Verified: 13/13 tests pass against `lostfound_test`. Local `.env` now uses
  port 5433 (the Docker container's host port; 5432 is a separate host Postgres).
- Open issue (Chunk 8): `PATCH /reports/{id}/status` still allows
  MATCHED -> RESOLVED directly; it sends the resolved notifications too.

### Flutter integration support (added alongside the app wiring)
- Added `GET /reports?mine=true` (auth required; the owner's reports in any
  status, including their own HIDDEN ones), `GET /claims/mine` (claims with the
  report they were filed on, WITHDRAWN excluded) and `POST /claims/{id}/withdraw`
  (claimant only, PENDING only; another user's claim returns 404). New module
  `app/api/v1/claims/`. No schema change: `WITHDRAWN` already exists.
- The public `GET /reports` list now hides CLOSED reports unless `status=CLOSED`
  is requested. The app's "delete" closes a report (there is no hard delete).
- `event_date` allows one day of slack so a client ahead of the server clock
  (timezone) can report "today".
- Fixed: validator errors (`ValueError`, e.g. password policy, future date)
  made the 422 handler crash with a 500 because it tried to JSON-encode the
  exception. The handler now returns only `loc`/`msg`/`type` and no longer echoes
  the submitted `input` (which could contain a password).
- Tests: `tests/test_my_reports_claims.py`. Verified 20/20 against a throwaway
  Postgres with the existing migration applied to `lostfound_test` only.
- Open: no owner-side claim UI, notifications UI, or photo upload in the app yet.
