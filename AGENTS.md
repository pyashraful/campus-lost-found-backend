# Backend Build Prompt: Campus Lost & Found (FastAPI + PostgreSQL, uv)

How to use this file:
1. Give the AI agent this whole file once (or save it as `AGENTS.md` / `CLAUDE.md` in the repo root).
2. Then tell it: **"Do Chunk N"**, or **"Pick the next unfinished chunk and complete it."**
3. Each chunk is self-contained. The agent must finish one chunk, verify it, tick it off in `PROGRESS.md`, and stop.

---

## PART A: Shared context (applies to every chunk)

### Project
Backend for "Campus Lost & Found", a mobile app (Flutter client) where students report lost/found items, search them, submit private ownership claims, and arrange handovers. Admins moderate reports. This is a small academic project (SD3, 0.75 credit): keep it clean, simple, and correct. Do not over-engineer.

### Stack (fixed)
- Python 3.12, **uv** for everything (env, deps, running commands)
- FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.x (typed `Mapped[]` style, **sync** sessions with `psycopg` v3), Alembic
- PostgreSQL 16 (via Docker Compose for local dev)
- Auth: JWT access tokens (PyJWT), password hashing with Argon2id (`pwdlib[argon2]`)
- Tests: pytest + httpx `TestClient`; lint/format: ruff

### Folder layout (create exactly this)
```
backend/
├── app/
│   ├── main.py
│   ├── core/            # config.py, security.py, errors.py, logging.py
│   ├── api/v1/          # router.py, endpoints/
│   ├── models/          # SQLAlchemy models
│   ├── schemas/         # Pydantic request/response schemas
│   ├── services/        # business rules, status transitions, permissions
│   ├── repositories/    # DB queries (keep lightweight)
│   ├── db/              # base.py, session.py
│   └── dependencies/    # auth, db, role dependencies
├── alembic/
├── tests/
├── uploads/             # gitignored, local image storage
├── pyproject.toml
├── alembic.ini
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

### uv command conventions
```bash
uv run pytest                      # run tests
uv run ruff check . && uv run ruff format .
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "message"
uv run uvicorn app.main:app --reload
uv add <pkg>        # runtime dependency
uv add --dev <pkg>  # dev dependency
```
Never use `pip` directly. Commit `uv.lock`.

### Agent working protocol (every chunk)
1. Read `PROGRESS.md`. Confirm all dependencies of your chunk are ticked. If not, say so and stop.
2. Implement **only** your chunk. Do not start other chunks or refactor unrelated code.
3. Run the chunk's verification commands. Fix failures before finishing.
4. Tick the chunk in `PROGRESS.md` and add a 2–3 line note (what was built, any decisions, open issues).
5. Reply with: files created/changed, how to verify, and anything the next chunk must know.
6. If requirements are ambiguous, choose the simplest reasonable option, state it in `PROGRESS.md`, and continue. Do not block.

---

## PART B: Chunks

### Chunk 0: Project scaffold with uv
**Depends on:** none
**Goal:** Runnable empty project with tooling.
**Do:**
- `uv init backend --app` (or equivalent), set Python 3.12.
- Add runtime deps: `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `pydantic-settings`, `pyjwt`, `pwdlib[argon2]`, `python-multipart`, `email-validator`.
- Add dev deps: `pytest`, `httpx`, `ruff`.
- Create the folder layout above (with `__init__.py` files).
- `docker-compose.yml` with PostgreSQL 16 (named volume, env-based credentials) plus a second database `lostfound_test` for tests (init script or documented command).
- `.env.example`: `DATABASE_URL`, `TEST_DATABASE_URL`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `CORS_ORIGINS`.
- `.gitignore` (`.env`, `uploads/`, `.venv/`, `__pycache__/`), ruff and pytest config in `pyproject.toml`.
- Create `PROGRESS.md` with a checklist of all chunks (0–15) and `README.md` skeleton.
**Done when:** `uv sync` works, `docker compose up -d` starts Postgres, `uv run pytest` runs (even with 0 tests), `uv run ruff check .` passes.

### Chunk 1: Config, DB session, app factory, errors, health check
**Depends on:** 0
**Do:**
- `core/config.py` using pydantic-settings (reads `.env`).
- `db/base.py` (DeclarativeBase with naming convention for constraints), `db/session.py` (engine, `SessionLocal`, `get_db` dependency).
- `main.py`: create app, include `/api/v1` router, CORS from config, OpenAPI title/version.
- `core/errors.py`: custom exceptions (`NotFoundError`, `ForbiddenError`, `ConflictError`, `ValidationAppError`, `UnauthorizedError`) plus exception handlers that return the standard error JSON (also wrap FastAPI validation errors into the same format).
- `GET /api/v1/health` returns `{"status":"ok","db":"ok"}` (checks DB with `SELECT 1`).
- `tests/conftest.py`: test DB engine, per-test transaction rollback or table reset, `client` fixture overriding `get_db`.
**Done when:** health test passes; unknown route and invalid body return the standard error shape.

### Chunk 2: Models and initial Alembic migration
**Depends on:** 1
**Do:** SQLAlchemy models (typed, with timestamps `created_at`/`updated_at`, enums as native Postgres enums or constrained strings) for:
- `User` (id, name, email unique, student_id nullable unique, password_hash, role [USER/MODERATOR/ADMIN], account_status [ACTIVE/SUSPENDED])
- `Category` (id, name unique, is_active), `Location` (id, building, area, is_active)
- `ItemReport` (id, reporter_id FK, type LOST/FOUND, title, description, category_id FK, location_id FK, event_date, image_key nullable, status, moderation_status, custody_type nullable, resolved_at nullable)
- `Claim` (id, report_id FK, claimant_id FK, evidence_text, status, reviewed_by FK nullable, reviewed_at nullable, review_note nullable)
- `Notification` (id, user_id FK, type, message, related_report_id nullable, is_read, created_at)
- `Flag` (id, report_id FK, reporter_id FK, reason, created_at; unique per user+report)
- `AuditLog` (id, actor_id, action, entity_type, entity_id, reason nullable, created_at)
- Indexes: report (type, status, moderation_status, category_id, location_id, event_date, created_at); claim (report_id, claimant_id); notification (user_id, is_read).
- Partial unique index: one **active** (PENDING/APPROVED) claim per (report_id, claimant_id).
- Configure `alembic/env.py` to use app settings and metadata. Generate the initial migration and review it by hand.
**Done when:** `uv run alembic upgrade head` works on a fresh DB and `alembic downgrade base` works (covers TC-20). Add a test that migrates a fresh DB.

### Chunk 3: Security core and auth endpoints
**Depends on:** 2
**Do:**
- `core/security.py`: `hash_password`, `verify_password` (Argon2id), `create_access_token`, `decode_token` (short expiry, `sub`, `exp`, `iat`).
- Password policy (min 8 chars, letter + number), documented in schema validation.
- Schemas: `RegisterRequest` (name, email, student_id optional, password), `LoginRequest`, `TokenResponse`, `UserPublicMe`.
- `POST /auth/register`: reject duplicate email (409 with generic-safe message); **ignore/forbid any `role` field**; new users are always `USER`.
- `POST /auth/login`: generic "invalid credentials" for both unknown email and wrong password; reject SUSPENDED accounts with a safe message.
- `GET /users/me` (authenticated).
- `dependencies/auth.py`: `get_current_user` (Bearer token), `require_role(...)` helpers (`require_admin`, `require_staff` = moderator/admin).
- Logout: stateless; document that the client discards the token (optional token denylist is out of scope).
**Tests:** TC-01, TC-02, TC-03; role field in register payload is ignored; expired/invalid token returns 401; suspended user blocked.

### Chunk 4: User profile update and reference data
**Depends on:** 3
**Do:**
- `PATCH /users/me`: only `name` and optional `student_id`; reject any attempt to change role, email, status.
- `GET /categories`, `GET /locations` (active only, public/authenticated per decision in PROGRESS.md).
- `scripts/seed.py` (run with `uv run python -m app.scripts.seed`): idempotent seed of ~8 categories (ID Card, Wallet, Phone, Laptop, Keys, Bag, Calculator, Others) and ~10 campus locations (Library, Cafeteria, Academic Building 1/2, Central Field, etc.), plus an admin user from env vars.
**Tests:** profile update works; privilege escalation attempt rejected (FR-AUTH-08, BR-05).

### Chunk 5: Reports: create, read, edit
**Depends on:** 4
**Do:**
- Schemas: `ReportCreate`, `ReportUpdate`, `ReportPublic` (id, type, title, description, category, location, event_date, status, image_url, created_at, public reporter display name only), `ReportOwner` (adds moderation_status, custody_type, claim counts).
- `POST /reports`: validate required fields (title length, description, category/location exist and active, event_date not in the future). FOUND may include `custody_type`. Reporter id comes from the token, never the body.
- `GET /reports/{id}`: hidden reports return 404 to non-owner/non-staff; public view never exposes sensitive fields.
- `PATCH /reports/{id}`: owner (or staff) only, only while status is OPEN or MATCHED; cannot modify status/moderation fields here.
- `services/report_service.py` holds permission and rule checks.
**Tests:** TC-04, TC-05, TC-06, TC-08, TC-09.

### Chunk 6: Listing, search, filter, pagination
**Depends on:** 5
**Do:**
- `GET /reports` with query params: `q` (title + description, case-insensitive; use `ILIKE`, optionally Postgres full-text), `type`, `category_id`, `location_id`, `date_from`, `date_to`, `sort` (allowlist: `newest`; optional `oldest`), `limit` (default 20, max 50), `offset`.
- Default view: status in OPEN/MATCHED and moderation_status != HIDDEN. Add `mine=true` option to list the current user's reports (any status) and `status` filter for owner view.
- Response: `{items: [...], total, limit, offset}`.
- Validate all filter/sort values against allowlists; reject unknown sort fields.
**Tests:** TC-07, TC-18 (empty result returns empty list, not an error), pagination boundaries, resolved/closed excluded by default (FR-SEARCH-09), hidden never listed publicly.

### Chunk 7: Image upload
**Depends on:** 5
**Do:**
- `StorageService` interface with `LocalStorage` implementation (saves under `UPLOAD_DIR`); structured so S3/Supabase could replace it later.
- `POST /reports/{id}/image` (owner only): accept JPEG/PNG/WebP, max `MAX_UPLOAD_MB`; verify content type by reading file bytes (magic bytes), not just filename; generate random UUID filename; delete old image on replace.
- Serve via `GET /media/{key}` (static, safe path handling, no directory traversal) or return a URL built from config.
- `image_url` appears in report schemas.
**Tests:** TC-16 (unsupported type and oversized rejected), non-owner upload denied, path traversal attempt blocked.

### Chunk 8: Report status service and transitions
**Depends on:** 5
**Do:**
- `services/status_service.py` with an explicit transition table, for example:
  OPEN → MATCHED | CLOSED | RESOLVED; MATCHED → OPEN | RESOLVED | CLOSED; RESOLVED and CLOSED are terminal except an authorized **reopen** to OPEN.
- `PATCH /reports/{id}/status` body `{action: "close" | "reopen"}` (owner/staff). `resolve` is **not** allowed here; it only happens through the handover action in Chunk 9.
- Invalid transitions return 409 with a clear code. Closing sets nothing on claims except pending claims become WITHDRAWN or REJECTED (document choice).
**Tests:** every allowed and disallowed transition; non-owner denied.

### Chunk 9: Claims and recovery workflow
**Depends on:** 6, 8
**Do:**
- `POST /reports/{id}/claims`: authenticated; report must be FOUND, active (OPEN/MATCHED), not hidden, not owned by the claimant; one active claim per user per report (409 otherwise). Store `evidence_text` privately. Claim starts PENDING.
- `GET /reports/{id}/claims`: only the report owner/custodian, the claimant (sees only their own), or staff. Evidence visible only to those participants.
- `GET /claims/mine`: claimant's own claims with status.
- `PATCH /claims/{id}/status`: `{action: "approve" | "reject" | "withdraw", note?}`.
  - approve/reject: reviewer = report owner/custodian or staff; **claimant can never approve own claim**; sets `reviewed_by`, `reviewed_at`; only from PENDING. Approve sets report to MATCHED; only one APPROVED claim per report at a time (use a transaction and row lock).
  - withdraw: claimant only, only from PENDING.
- `POST /claims/{id}/confirm-handover`: reviewer (owner/custodian/staff) confirms return for an APPROVED claim → report RESOLVED with `resolved_at`; other pending claims auto-rejected; all in **one transaction**.
- Resolved reports reject new claims (FR-CLAIM-12); reopen by authorized user allowed via Chunk 8.
**Tests:** TC-10, TC-11, TC-12, TC-13, TC-14; duplicate claim; claim on own report; claim on resolved report; race-safe single approval.

### Chunk 10: Notifications
**Depends on:** 9
**Do:**
- `services/notification_service.py` with `notify(user_id, type, message, report_id)`; messages must be safe and non-sensitive (never include evidence).
- Trigger inside existing workflow transactions: claim submitted → reporter; claim approved/rejected → claimant; report resolved → reporter and claimant.
- `GET /notifications` (paginated, newest first, `unread_only` flag), `PATCH /notifications/{id}/read` (owner only), `POST /notifications/read-all`.
**Tests:** notification created per event; users cannot read or mark others' notifications.

### Chunk 11: Flags, moderation, and audit log
**Depends on:** 5
**Do:**
- `POST /reports/{id}/flags` (authenticated, reason required, one flag per user per report). First flag sets moderation_status FLAGGED.
- Admin/moderator endpoints (staff dependency on every route):
  - `GET /admin/reports` (filters: moderation_status, status, type; includes hidden)
  - `PATCH /admin/reports/{id}/moderation` body `{action: "hide" | "restore", reason}` (reason required)
  - `GET /admin/stats` (counts: total, open, resolved, flagged)
  - `GET/POST/PATCH /admin/categories` (create, rename, deactivate; never hard delete)
  - Optional: `PATCH /admin/users/{id}/status` (suspend/activate; must not break active claims/audit)
- `services/audit_service.py`: write an `AuditLog` row for hide/restore, category changes, user suspension, in the same transaction.
**Tests:** TC-15, TC-19; non-staff denied on every admin route; hidden report disappears from public list and detail; restore brings it back.

### Chunk 12: Hardening: rate limiting, logging, CORS, headers
**Depends on:** 3 (can run after any later chunk)
**Do:**
- Simple rate limiting on `/auth/login`, `/auth/register`, and report creation (e.g. `slowapi` or a small in-memory limiter; document its limits).
- `core/logging.py`: structured logs with a redaction filter (passwords, tokens, `evidence_text`). Request-id middleware.
- Tighten CORS to configured origins; add basic security headers.
- Confirm no response model leaks private fields (add a test that scans public responses for forbidden keys: `password_hash`, `evidence_text`, `student_id`).
**Tests:** login rate limit returns 429; privacy leak test passes.

### Chunk 13: Test completion and acceptance matrix
**Depends on:** 3–11
**Do:**
- Create `tests/ACCEPTANCE.md` mapping **TC-01 … TC-20** (from the SRS) to concrete pytest test names; fill any gaps with new tests.
- Add factories/fixtures (`make_user`, `auth_headers`, `make_report`, `make_claim`).
- Add a full vertical-slice test: register → login → create FOUND report → search finds it → second user claims → owner approves → handover → report RESOLVED and excluded from default list.
- Add the three critical security tests: unauthorized report edit, unauthorized claim review, private evidence exposure.
- Report coverage with `uv run pytest --cov=app` (add `pytest-cov` as dev dep) and aim for 80%+ on `services/`.
**Done when:** whole suite passes from a fresh DB.

### Chunk 14: API contract and Flutter handoff
**Depends on:** 3–11
**Do:**
- Improve OpenAPI: tags, summaries, response models, and example payloads for each endpoint; document error codes.
- Generate `docs/API.md` from `/openapi.json` (endpoint table: method, path, auth, request, response, errors).
- Export `openapi.json` into `docs/` and add a short `docs/FLUTTER_INTEGRATION.md`: base URL for Android emulator (`http://10.0.2.2:8000`) vs physical device (LAN IP), auth header format, pagination format, error format, image upload (multipart) example, enum values for statuses.
**Done when:** a developer can build the Flutter client from the docs alone.

### Chunk 15: Docs, Docker, and demo readiness
**Depends on:** all
**Do:**
- `README.md`: prerequisites, `uv sync`, `docker compose up -d`, migrate, seed, run, test, and troubleshooting.
- `Dockerfile` for the API (multi-stage, uv-based, non-root user) and extend `docker-compose.yml` with an `api` service (optional profile).
- `scripts/demo_data.py`: sample users (student A, student B, admin), 10–15 realistic reports (e.g. "Black JBL speaker", "Casio fx-991 calculator", "Blue Hydro Flask"), and one claim in each status so the demo shows every state.
- `docs/DEMO_SCRIPT.md`: step-by-step lost-to-recovered walkthrough for the presentation.
- Final checklist against the SRS "Definition of Done" in `PROGRESS.md`.

---

## PART C: Dependency map (quick reference)

```
0 → 1 → 2 → 3 → 4 → 5 ─┬→ 6 ─┐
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
(agent appends notes here)
```

---

## Example instructions to the agent

- "Read this file. Do **Chunk 0** only, then stop."
- "Do **Chunk 9**. Check dependencies in PROGRESS.md first."
- "Pick the next unchecked chunk whose dependencies are complete, finish it, and update PROGRESS.md."
