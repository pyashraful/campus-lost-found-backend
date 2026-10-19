# Backend Build Prompt: Campus Lost & Found (FastAPI + PostgreSQL, uv)

## Version 2: Database schema and migrations are handled MANUALLY by the developer

How to use this file:

1. Give the AI agent this whole file once (or save it as `AGENTS.md` / `CLAUDE.md` in the repo root).
2. Then tell it: **"Do Chunk N"**, or **"Pick the next unfinished chunk and complete it."**
3. Each chunk is self-contained. The agent finishes one chunk, verifies it, ticks it off in `PROGRESS.md`, and stops.

**What changed from v1:** there is no Alembic and no automatic table creation. The developer creates and changes tables by hand. The agent writes the SQLAlchemy models and a reference `schema.sql`, but **never runs DDL against any database**.

---

## PART A: Shared context (applies to every chunk)

### Project

Backend for "Campus Lost & Found", a mobile app (Flutter client) where students report lost/found items, search them, submit private ownership claims, and arrange handovers. Admins moderate reports. This is a small academic project (SD3, 0.75 credit): keep it clean, simple, and correct. Do not over-engineer.

### Stack (fixed)

- Python 3.12, **uv** for everything (env, deps, running commands)
- FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.x (typed `Mapped[]` style, **sync** sessions with `psycopg` v3)
- PostgreSQL 16 (via Docker Compose for local dev)
- **No Alembic. No migration tool.** Schema is managed manually (see Part A, "Manual database policy").
- Auth: JWT access tokens (PyJWT), password hashing with Argon2id (`pwdlib[argon2]`)
- Tests: pytest + httpx `TestClient`; lint/format: ruff

### Manual database policy (CRITICAL, read before every chunk)

The developer creates and modifies all tables manually (psql, pgAdmin, DBeaver, etc.). Therefore the agent MUST:

1. **Never** call `Base.metadata.create_all()`, `drop_all()`, or any code that creates, alters, or drops tables/columns/indexes/types, at app startup, in tests, in scripts, or anywhere else.
2. **Never** add or use Alembic or any migration tool.
3. **Never** execute DDL (`CREATE/ALTER/DROP`) against any database, even a test one. The agent may run `SELECT` queries and ordinary data writes (INSERT/UPDATE/DELETE of rows) as part of the app and tests.
4. Treat `docs/schema/schema.sql` as the **source of truth** for the schema. SQLAlchemy models must match it exactly (table names, column names, types, nullability, defaults, constraints).
5. If a chunk needs a schema change (new column, index, constraint, table):
   - Do **not** apply it. Write a numbered SQL file `docs/schema/changes/NNN_short_description.sql` (idempotent where possible, e.g. `ADD COLUMN IF NOT EXISTS`).
   - Update `docs/schema/schema.sql` to the new full state and update the models.
   - Add an entry under **"Manual DB steps pending"** in `PROGRESS.md` stating the file to run and which chunk needs it.
   - Finish the code, but mark the chunk as **"done, waiting for manual DB step"** if its tests cannot pass until the developer applies the SQL.
6. If a required table or column is missing at test time, fail with a clear message such as: `Schema mismatch: apply docs/schema/schema.sql (or pending files in docs/schema/changes/) to the test database.` Do not try to fix it by creating tables.
7. Use plain `VARCHAR` + `CHECK` constraints for status/type fields instead of native Postgres ENUM types, so the developer can change allowed values easily by hand.
8. Tests clean data with `TRUNCATE ... RESTART IDENTITY CASCADE` (or transaction rollback) on the test database. TRUNCATE removes rows only, which is allowed.

### Folder layout (create exactly this)

```
backend/
├── app/
│   ├── main.py
│   ├── core/            # config.py, security.py, errors.py, logging.py
│   ├── api/v1/          # router.py, endpoints/
│   ├── models/          # SQLAlchemy models (mirror schema.sql)
│   ├── schemas/         # Pydantic request/response schemas
│   ├── services/        # business rules, status transitions, permissions
│   ├── repositories/    # DB queries (keep lightweight)
│   ├── db/              # base.py, session.py
│   ├── dependencies/    # auth, db, role dependencies
│   └── scripts/         # seed.py, check_schema.py, demo_data.py
├── docs/
│   └── schema/
│       ├── schema.sql       # full reference DDL (source of truth)
│       └── changes/         # NNN_description.sql files for incremental manual changes
├── tests/
├── uploads/             # gitignored, local image storage
├── pyproject.toml
├── docker-compose.yml
├── .env.example
├── PROGRESS.md
└── README.md
```

### Non-negotiable rules

1. Route handlers stay thin. Business rules and permission checks live in `services/`.
2. **All authorization is enforced on the backend.** Never trust client-supplied role, owner id, or status.
3. Never return ORM objects directly. Always use response schemas. Public schemas must never include password hashes, private claim evidence, student ID, or internal fields.
4. Keep **three separate status fields**: report `status` (OPEN, MATCHED, RESOLVED, CLOSED), claim `status` (PENDING, APPROVED, REJECTED, WITHDRAWN), report `moderation_status` (NORMAL, FLAGGED, HIDDEN). Allowed transitions are enforced in `services/`.
5. Claim approval is not proof of handover. Resolving a report requires a separate valid resolution action.
6. API prefix `/api/v1`. Consistent error format: `{"error": {"code": "...", "message": "...", "details": null}}`.
7. No secrets in code. Config via environment variables; commit `.env.example` only.
8. Do not log passwords, tokens, or claim evidence.
9. Use foreign keys, indexes, and transactions where status changes touch multiple rows. Avoid hard deletes that break claims or audit history.
10. Out of scope (do NOT build): chat, GPS, AI matching, payments, push notifications, microservices.
11. Follow the **Manual database policy** above in every chunk.

### uv command conventions

```bash
uv run pytest                                  # run tests
uv run ruff check . && uv run ruff format .
uv run uvicorn app.main:app --reload
uv run python -m app.scripts.check_schema      # read-only schema vs models check
uv run python -m app.scripts.seed              # insert seed rows (tables must exist)
uv add <pkg>        # runtime dependency
uv add --dev <pkg>  # dev dependency
```

Never use `pip` directly. Commit `uv.lock`.

### Agent working protocol (every chunk)

1. Read `PROGRESS.md`. Confirm all dependencies of your chunk are ticked. If not, say so and stop.
2. Implement **only** your chunk. Do not start other chunks or refactor unrelated code.
3. Run the chunk's verification commands. Fix failures before finishing (but never by creating tables).
4. If the tables your chunk needs are not in the database yet, stop and tell the developer exactly which SQL file to apply.
5. Tick the chunk in `PROGRESS.md` and add a 2–3 line note (what was built, decisions, open issues, any pending manual DB steps).
6. Reply with: files created/changed, how to verify, any SQL the developer must run, and anything the next chunk must know.
7. If requirements are ambiguous, choose the simplest reasonable option, state it in `PROGRESS.md`, and continue. Do not block.

---

## PART B: Chunks

### Chunk 0: Project scaffold with uv

**Depends on:** none
**Goal:** Runnable empty project with tooling.
**Do:**

- `uv init backend --app` (or equivalent), set Python 3.12.
- Add runtime deps: `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `psycopg[binary]`, `pydantic-settings`, `pyjwt`, `pwdlib[argon2]`, `python-multipart`, `email-validator`. (**No alembic.**)
- Add dev deps: `pytest`, `httpx`, `ruff`.
- Create the folder layout above (with `__init__.py` files), including empty `docs/schema/changes/`.
- `docker-compose.yml` with PostgreSQL 16 (named volume, env-based credentials). It should create two **empty** databases: `lostfound` and `lostfound_test`. No tables are created.
- `.env.example`: `DATABASE_URL`, `TEST_DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `CORS_ORIGINS`.
- `.gitignore` (`.env`, `uploads/`, `.venv/`, `__pycache__/`), ruff and pytest config in `pyproject.toml`.
- Create `PROGRESS.md` (use the template in Part D, including the "Manual DB steps pending" section) and a `README.md` skeleton with a **"Manual database setup"** section placeholder.
  **Done when:** `uv sync` works, `docker compose up -d` starts Postgres with two empty databases, `uv run pytest` runs (even with 0 tests), `uv run ruff check .` passes.

### Chunk 1: Config, DB session, app factory, errors, health check

**Depends on:** 0
**Do:**

- `core/config.py` using pydantic-settings (reads `.env`).
- `db/base.py` (DeclarativeBase with a naming convention matching the constraint names used in `schema.sql`), `db/session.py` (engine, `SessionLocal`, `get_db` dependency). **No table creation anywhere.**
- `main.py`: create app, include `/api/v1` router, CORS from config, OpenAPI title/version. No startup hooks that touch the schema.
- `core/errors.py`: custom exceptions (`NotFoundError`, `ForbiddenError`, `ConflictError`, `ValidationAppError`, `UnauthorizedError`) plus exception handlers returning the standard error JSON (wrap FastAPI validation errors too).
- `GET /api/v1/health` returns `{"status":"ok","db":"ok"}` (checks DB with `SELECT 1`).
- `tests/conftest.py`: engine for `TEST_DATABASE_URL`, a `client` fixture overriding `get_db`, and a cleanup fixture that runs `TRUNCATE` on all app tables between tests (skip tables that do not exist yet). It must never create tables.
  **Done when:** health test passes; unknown route and invalid body return the standard error shape.

### Chunk 2: SQLAlchemy models and reference schema SQL (no execution)

**Depends on:** 1
**Goal:** Models and a complete `schema.sql` that the developer will run manually.
**Do:**

- Write `docs/schema/schema.sql`: full, readable, commented PostgreSQL DDL for all tables below, using `VARCHAR` + `CHECK` for enums, `TIMESTAMPTZ` for timestamps, explicit constraint and index names, `IF NOT EXISTS` where practical. Include a short header with instructions on how to apply it (psql command and a GUI note) and a matching **drop script comment block** for resetting a dev database.
- Write SQLAlchemy 2.x models (typed `Mapped[]`) that mirror the SQL exactly:
  - `users` (id, name, email unique, student_id nullable unique, password_hash, role [USER/MODERATOR/ADMIN], account_status [ACTIVE/SUSPENDED], created_at, updated_at)
  - `categories` (id, name unique, is_active), `locations` (id, building, area, is_active)
  - `item_reports` (id, reporter_id FK, type LOST/FOUND, title, description, category_id FK, location_id FK, event_date, image_key nullable, status, moderation_status, custody_type nullable, created_at, updated_at, resolved_at nullable)
  - `claims` (id, report_id FK, claimant_id FK, evidence_text, status, reviewed_by FK nullable, reviewed_at nullable, review_note nullable, created_at, updated_at)
  - `notifications` (id, user_id FK, type, message, related_report_id nullable, is_read, created_at)
  - `flags` (id, report_id FK, reporter_id FK, reason, created_at; unique per user+report)
  - `audit_logs` (id, actor_id, action, entity_type, entity_id, reason nullable, created_at)
- Indexes: report (type, status, moderation_status, category_id, location_id, event_date, created_at); claim (report_id, claimant_id); notification (user_id, is_read).
- **Partial unique index:** one active (PENDING/APPROVED) claim per (report_id, claimant_id).
- `updated_at` is maintained by SQLAlchemy `onupdate` (no DB triggers, to keep manual setup simple).
- `app/scripts/check_schema.py`: **read-only**. Uses SQLAlchemy `inspect()` to compare tables/columns/nullability in the database with the models and prints a clear report (OK, missing table, missing column, type mismatch). Exit code 1 on mismatch.
- A test `tests/test_schema_matches_models.py` that runs the same comparison against the test DB and fails with the "apply schema.sql" message if mismatched.
- **Do NOT execute `schema.sql`.**
- In `PROGRESS.md` under "Manual DB steps pending", add: "Apply `docs/schema/schema.sql` to `lostfound` and `lostfound_test`."
  **Done when:** models import cleanly, `schema.sql` is complete and reviewed, and (after the developer applies it) `uv run python -m app.scripts.check_schema` reports OK.

### Chunk 3: Security core and auth endpoints

**Depends on:** 2 (and schema applied by developer)
**Do:**

- `core/security.py`: `hash_password`, `verify_password` (Argon2id), `create_access_token`, `decode_token` (short expiry, `sub`, `exp`, `iat`).
- Password policy (min 8 chars, letter + number) in schema validation.
- Schemas: `RegisterRequest` (name, email, student_id optional, password), `LoginRequest`, `TokenResponse`, `UserPublicMe`.
- `POST /auth/register`: reject duplicate email (409); **ignore/forbid any `role` field**; new users are always `USER`.
- `POST /auth/login`: generic "invalid credentials" for unknown email and wrong password; reject SUSPENDED accounts safely.
- `GET /users/me` (authenticated).
- `dependencies/auth.py`: `get_current_user` (Bearer token), `require_role(...)`, `require_admin`, `require_staff` (moderator/admin).
- Logout is stateless; document that the client discards the token.
  **Tests:** TC-01, TC-02, TC-03; role field ignored; expired/invalid token → 401; suspended user blocked.

### Chunk 4: User profile update and reference data

**Depends on:** 3
**Do:**

- `PATCH /users/me`: only `name` and optional `student_id`; reject attempts to change role, email, status.
- `GET /categories`, `GET /locations` (active only).
- `app/scripts/seed.py`: idempotent **row** seed (INSERT … skip if exists) of ~8 categories (ID Card, Wallet, Phone, Laptop, Keys, Bag, Calculator, Others), ~10 campus locations, and an admin user from env vars. If tables are missing, exit with the "apply schema.sql first" message. It must not create tables.
  **Tests:** profile update works; privilege escalation rejected (FR-AUTH-08, BR-05).

### Chunk 5: Reports: create, read, edit

**Depends on:** 4
**Do:**

- Schemas: `ReportCreate`, `ReportUpdate`, `ReportPublic` (id, type, title, description, category, location, event_date, status, image_url, created_at, public reporter display name only), `ReportOwner` (adds moderation_status, custody_type, claim counts).
- `POST /reports`: validate required fields (title length, description, category/location exist and are active, event_date not in the future). FOUND may include `custody_type`. Reporter id from token only.
- `GET /reports/{id}`: hidden reports return 404 to non-owner/non-staff; public view never exposes sensitive fields.
- `PATCH /reports/{id}`: owner (or staff) only, only while status is OPEN or MATCHED; cannot modify status/moderation fields here.
- `services/report_service.py` holds permission and rule checks.
  **Tests:** TC-04, TC-05, TC-06, TC-08, TC-09.

### Chunk 6: Listing, search, filter, pagination

**Depends on:** 5
**Do:**

- `GET /reports` with query params: `q` (title + description, case-insensitive `ILIKE`), `type`, `category_id`, `location_id`, `date_from`, `date_to`, `sort` (allowlist: `newest`; optional `oldest`), `limit` (default 20, max 50), `offset`.
- Default view: status in OPEN/MATCHED and moderation_status != HIDDEN. Add `mine=true` for the current user's reports (any status) and a `status` filter for the owner view.
- Response: `{items: [...], total, limit, offset}`.
- Validate filters/sort against allowlists. If you think extra indexes (e.g. a trigram or full-text index) would help, **do not create them**: write a `docs/schema/changes/NNN_*.sql` file and add it to "Manual DB steps pending".
  **Tests:** TC-07, TC-18 (empty list, not an error), pagination boundaries, resolved/closed excluded by default (FR-SEARCH-09), hidden never listed publicly.

### Chunk 7: Image upload

**Depends on:** 5
**Do:**

- `StorageService` interface with `LocalStorage` implementation (under `UPLOAD_DIR`), replaceable by S3/Supabase later.
- `POST /reports/{id}/image` (owner only): accept JPEG/PNG/WebP, max `MAX_UPLOAD_MB`; verify type by magic bytes, not filename; random UUID filename; delete old image on replace.
- Serve via `GET /media/{key}` with safe path handling (no traversal), or return a URL built from config.
- `image_url` appears in report schemas. (The `image_key` column already exists in `schema.sql`.)
  **Tests:** TC-16 (unsupported type and oversized rejected), non-owner upload denied, path traversal blocked.

### Chunk 8: Report status service and transitions

**Depends on:** 5
**Do:**

- `services/status_service.py` with an explicit transition table: OPEN → MATCHED | CLOSED | RESOLVED; MATCHED → OPEN | RESOLVED | CLOSED; RESOLVED and CLOSED terminal except an authorized **reopen** to OPEN.
- `PATCH /reports/{id}/status` body `{action: "close" | "reopen"}` (owner/staff). `resolve` is **not** allowed here; it only happens through handover confirmation in Chunk 9.
- Invalid transitions return 409 with a clear code. Closing a report withdraws its pending claims (document the choice).
  **Tests:** every allowed and disallowed transition; non-owner denied.

### Chunk 9: Claims and recovery workflow

**Depends on:** 6, 8
**Do:**

- `POST /reports/{id}/claims`: authenticated; report must be FOUND, active (OPEN/MATCHED), not hidden, not owned by the claimant; one active claim per user per report (409 otherwise; rely on the partial unique index **and** a service-level check). Claim starts PENDING.
- `GET /reports/{id}/claims`: only the report owner/custodian, the claimant (own claim only), or staff. Evidence visible only to those participants.
- `GET /claims/mine`: claimant's own claims with status.
- `PATCH /claims/{id}/status`: `{action: "approve" | "reject" | "withdraw", note?}`.
  - approve/reject: reviewer = report owner/custodian or staff; **claimant can never approve own claim**; sets `reviewed_by`, `reviewed_at`; only from PENDING. Approve sets report to MATCHED; only one APPROVED claim per report at a time (transaction + row lock).
  - withdraw: claimant only, only from PENDING.
- `POST /claims/{id}/confirm-handover`: reviewer confirms return for an APPROVED claim → report RESOLVED with `resolved_at`; other pending claims auto-rejected; all in **one transaction**.
- Resolved reports reject new claims (FR-CLAIM-12); reopen via Chunk 8.
  **Tests:** TC-10, TC-11, TC-12, TC-13, TC-14; duplicate claim; claim on own report; claim on resolved report; race-safe single approval.

### Chunk 10: Notifications

**Depends on:** 9
**Do:**

- `services/notification_service.py` with `notify(user_id, type, message, report_id)`; messages safe and non-sensitive (never include evidence).
- Triggers inside existing workflow transactions: claim submitted → reporter; approved/rejected → claimant; resolved → reporter and claimant.
- `GET /notifications` (paginated, newest first, `unread_only`), `PATCH /notifications/{id}/read` (owner only), `POST /notifications/read-all`.
  **Tests:** notification per event; users cannot read/mark others' notifications.

### Chunk 11: Flags, moderation, and audit log

**Depends on:** 5
**Do:**

- `POST /reports/{id}/flags` (authenticated, reason required, one per user per report). First flag sets moderation_status FLAGGED.
- Staff-only endpoints (staff dependency on every route):
  - `GET /admin/reports` (filters: moderation_status, status, type; includes hidden)
  - `PATCH /admin/reports/{id}/moderation` body `{action: "hide" | "restore", reason}` (reason required)
  - `GET /admin/stats` (total, open, resolved, flagged)
  - `GET/POST/PATCH /admin/categories` (create, rename, deactivate; never hard delete)
  - Optional: `PATCH /admin/users/{id}/status` (suspend/activate)
- `services/audit_service.py`: write an `audit_logs` row for hide/restore, category changes, user suspension, in the same transaction.
  **Tests:** TC-15, TC-19; non-staff denied on every admin route; hidden report disappears from public list/detail; restore brings it back.

### Chunk 12: Hardening: rate limiting, logging, CORS, headers

**Depends on:** 3 (can run after any later chunk)
**Do:**

- Simple rate limiting on `/auth/login`, `/auth/register`, and report creation (`slowapi` or a small in-memory limiter; document limits).
- `core/logging.py`: structured logs with a redaction filter (passwords, tokens, `evidence_text`). Request-id middleware.
- Tighten CORS to configured origins; add basic security headers.
- Add a test scanning public responses for forbidden keys (`password_hash`, `evidence_text`, `student_id`).
  **Tests:** login rate limit returns 429; privacy leak test passes.

### Chunk 13: Test completion and acceptance matrix

**Depends on:** 3–11
**Do:**

- Create `tests/ACCEPTANCE.md` mapping **TC-01 … TC-20** to concrete pytest test names. **TC-20 is manual in this version:** "Schema applies to a fresh database." Document the manual steps (create empty DB, run `schema.sql`, run `check_schema`) instead of an automated migration test.
- Add factories/fixtures (`make_user`, `auth_headers`, `make_report`, `make_claim`).
- Add a full vertical-slice test: register → login → create FOUND report → search finds it → second user claims → owner approves → handover → report RESOLVED and excluded from default list.
- Add the three critical security tests: unauthorized report edit, unauthorized claim review, private evidence exposure.
- Coverage via `pytest-cov` (dev dep); aim for 80%+ on `services/`.
  **Done when:** whole suite passes against a test DB where the developer has applied `schema.sql`.

### Chunk 14: API contract and Flutter handoff

**Depends on:** 3–11
**Do:**

- Improve OpenAPI: tags, summaries, response models, example payloads, documented error codes.
- Generate `docs/API.md` from `/openapi.json` (method, path, auth, request, response, errors) and export `docs/openapi.json`.
- Write `docs/FLUTTER_INTEGRATION.md`: base URL for Android emulator (`http://10.0.2.2:8000`) vs physical device (LAN IP), auth header format, pagination format, error format, multipart image upload example, enum values for all statuses.
  **Done when:** a developer can build the Flutter client from the docs alone.

### Chunk 15: Docs, Docker, and demo readiness

**Depends on:** all
**Do:**

- `README.md`: prerequisites, `uv sync`, `docker compose up -d`, **manual database setup** (apply `docs/schema/schema.sql`, then any `docs/schema/changes/*.sql` in numeric order, to both `lostfound` and `lostfound_test`), `check_schema`, seed, run, test, troubleshooting.
- `Dockerfile` for the API (multi-stage, uv-based, non-root user) and an optional `api` service in `docker-compose.yml`. The container must not create tables on startup.
- `app/scripts/demo_data.py`: sample users (student A, student B, admin), 10–15 realistic reports (e.g. "Black JBL speaker", "Casio fx-991 calculator", "Blue Hydro Flask"), and one claim in each status. Row inserts only.
- `docs/DEMO_SCRIPT.md`: step-by-step lost-to-recovered walkthrough.
- Final checklist against the SRS "Definition of Done" in `PROGRESS.md`.

---

## PART C: Dependency map (quick reference)

```
0 → 1 → 2 → [developer applies schema.sql] → 3 → 4 → 5 ─┬→ 6 ─┐
                                                          ├→ 7   ├→ 9 → 10
                                                          ├→ 8 ──┘
                                                          └→ 11
3 → 12      3–11 → 13, 14      all → 15
```

Chunks that can run in parallel once Chunk 5 is done: 6, 7, 8, 11.

## PART D: Starter `PROGRESS.md` template

```markdown
# Progress

- [ ] 0 Scaffold (uv)
- [ ] 1 Config / DB / errors / health
- [ ] 2 Models + schema.sql (no execution)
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

## Manual DB steps pending

(agent adds a line here whenever SQL must be applied by the developer; developer ticks it)

- [ ] (after Chunk 2) Apply docs/schema/schema.sql to `lostfound` and `lostfound_test`

## Decisions

(agent appends notes here)
```

---

## PART E: Developer's manual DB workflow (for you, not the agent)

1. Start Postgres: `docker compose up -d` (creates empty `lostfound` and `lostfound_test`).
2. After Chunk 2, review `docs/schema/schema.sql`, then apply it to **both** databases, for example:
   ```bash
   docker compose exec -T db psql -U <user> -d lostfound      < docs/schema/schema.sql
   docker compose exec -T db psql -U <user> -d lostfound_test < docs/schema/schema.sql
   ```
   (or paste it into pgAdmin/DBeaver's query window).
3. Verify: `uv run python -m app.scripts.check_schema`.
4. Seed reference data: `uv run python -m app.scripts.seed`.
5. Whenever `PROGRESS.md` lists a new file under "Manual DB steps pending", run that SQL file on both databases, tick it, then tell the agent to continue.
6. To reset a dev database, use the drop-script block at the top of `schema.sql`, then re-apply it.

---

## Example instructions to the agent

- "Read this file. Do **Chunk 0** only, then stop."
- "Do **Chunk 2**. Do not run any SQL; just write the models and `schema.sql`."
- "I applied the schema. Do **Chunk 3**."
- "Pick the next unchecked chunk whose dependencies are complete, finish it, and update PROGRESS.md."
