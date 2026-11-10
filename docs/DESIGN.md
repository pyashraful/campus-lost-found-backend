# Campus Lost & Found Backend: Design Document

| | |
|---|---|
| **Service** | `campus-lost-found-backend` (FastAPI) |
| **Client** | Flutter app (`campus_lost_found_app`): Android, iOS, web |
| **Status** | Chunks 0–9 in progress, 10–15 not started (see `PROGRESS.md`) |
| **Last reviewed** | 2026-11-09, against `16249b0` with the auth/users modules restored from `44b215b` |

Related docs: [DEPLOYMENT.md](DEPLOYMENT.md) (AWS) · [CICD.md](CICD.md) · [CICD_LEARNING.md](CICD_LEARNING.md)

---

## 1. Purpose and scope

Students report items they have **lost** or **found** on campus. Others can
search those reports. Someone who recognises a found item submits a **private
ownership claim** with evidence. The finder (or campus staff) reviews the claim,
and the item is handed over. Moderators and admins can hide abusive reports.

**In scope:** accounts and roles, lost/found reports, search and filtering,
one image per report, claims and handover, notifications, flags and moderation,
and an audit log.

**Out of scope (on purpose):** chat, GPS, AI matching, payments, push
notifications, and microservices. This is a small academic project (SD3), so
the design favours a simple, correct monolith over scale.

## 2. Tech stack

| Concern | Choice | Notes |
|---|---|---|
| Language / runtime | Python 3.12 | pinned in `.python-version` |
| Package & env manager | `uv` | `uv.lock` committed; never `pip` |
| Web framework | FastAPI + Pydantic v2 | sync `def` endpoints run in FastAPI's threadpool |
| Settings | pydantic-settings | reads env vars / `.env` |
| ORM | SQLAlchemy 2.x, typed `Mapped[]`, **sync** sessions | driver: `psycopg` v3 |
| Database | PostgreSQL 16 | Docker Compose locally |
| Migrations | Alembic | developer reviews and runs every migration |
| Auth | JWT (PyJWT, HS256) + Argon2id (`pwdlib`) | stateless; logout = client drops the token |
| File storage | local disk (`UPLOAD_DIR`), served at `/media` | can be swapped for S3-compatible storage later |
| Quality | pytest + httpx `TestClient`, ruff (lint + format) | |

## 3. System architecture

### 3.1 Context

```mermaid
flowchart LR
    student([Student<br/>Flutter app])
    staff([Moderator / Admin<br/>Flutter app])
    subgraph backend[Campus Lost & Found backend]
        api[FastAPI app<br/>/api/v1]
        media[/media static files/]
    end
    db[(PostgreSQL 16)]
    disk[(Upload storage<br/>UPLOAD_DIR)]

    student -- HTTPS + JWT --> api
    staff -- HTTPS + JWT --> api
    student -- GET image --> media
    api -- SQLAlchemy / psycopg --> db
    api -- write image --> disk
    media -- read --> disk
```

### 3.2 Layers inside the app

Each feature lives in `app/api/v1/<feature>/` and owns four files. A request
only flows downward through them:

```mermaid
flowchart TB
    client([HTTP request]) --> mw[Middleware<br/>CORS · exception handlers]
    mw --> ctrl[controllers.py<br/>routing, parsing, response shaping]
    ctrl -- Depends --> deps[dependencies/auth.py<br/>get_current_user · require_staff]
    ctrl -- Depends --> sess[db/session.py<br/>get_db → Session]
    ctrl --> svc[services.py<br/>business rules · permissions · transactions]
    svc --> models[models.py<br/>SQLAlchemy ORM]
    ctrl -. validates with .-> schemas[schemas.py<br/>Pydantic request / response]
    models --> pg[(PostgreSQL)]
    svc -. raises .-> errors[core/errors.py<br/>AppError subclasses]
    errors -. caught by .-> mw
```

| Layer | Path | Responsibility |
|---|---|---|
| App factory | `app/main.py` | builds the app, adds CORS, registers error handlers, mounts `/api/v1` and `/media` |
| Router | `app/api/v1/router.py` | includes every feature router under `/api/v1` |
| Controllers | `*/controllers.py` | HTTP only: params, dependencies, mapping ORM objects to response schemas |
| Schemas | `*/schemas.py` | Pydantic validation; public vs owner response shapes |
| Services | `*/services.py` | **all** business rules, permission checks, and commits |
| Models | `*/models.py` | SQLAlchemy tables and enums |
| Core | `app/core/` | `config.py` settings, `security.py` hashing/JWT, `errors.py` error format |
| Dependencies | `app/dependencies/auth.py` | bearer token → `User`; role guards |
| Metadata export | `app/models/__init__.py` | imports every model so Alembic sees the full `Base.metadata` |
| Scripts | `app/scripts/seed.py` | idempotent row seed: categories, locations, admin user |

**Design rules**

1. Controllers stay thin. Every permission check lives in a service.
2. All authorization happens on the server. The client never supplies a role, an owner id, or a status it is not allowed to set.
3. ORM objects are never returned directly; responses go through schemas. Public schemas never contain `password_hash`, `evidence_text`, `student_id`, or moderation internals.
4. The app never creates or alters tables. Schema changes go only through reviewed Alembic revisions.

## 4. Data model

```mermaid
erDiagram
    users ||--o{ item_reports : reports
    users ||--o{ claims : "submits (claimant_id)"
    users ||--o{ claims : "reviews (reviewed_by)"
    users ||--o{ notifications : receives
    users ||--o{ flags : raises
    users ||--o{ audit_logs : "acts (actor_id)"
    categories ||--o{ item_reports : classifies
    locations ||--o{ item_reports : "where"
    item_reports ||--o{ claims : receives
    item_reports ||--o{ flags : "flagged by"
    item_reports ||--o{ notifications : "related to"

    users {
        int id PK
        string name
        string email UK
        string student_id UK "nullable, private"
        string password_hash "never exposed"
        enum role "USER | MODERATOR | ADMIN"
        enum account_status "ACTIVE | SUSPENDED"
        timestamptz created_at
        timestamptz updated_at
    }
    categories {
        int id PK
        string name UK
        bool is_active
    }
    locations {
        int id PK
        string building
        string area
        bool is_active
    }
    item_reports {
        int id PK
        int reporter_id FK
        enum type "LOST | FOUND"
        string title
        text description
        int category_id FK
        int location_id FK
        date event_date "not in future"
        string image_key "nullable"
        enum status "OPEN | MATCHED | RESOLVED | CLOSED"
        enum moderation_status
        enum custody_type "nullable"
        timestamptz created_at
        timestamptz updated_at
        timestamptz resolved_at
    }
    claims {
        int id PK
        int report_id FK
        int claimant_id FK
        text evidence_text "private"
        enum status "PENDING | APPROVED | REJECTED | WITHDRAWN"
        int reviewed_by FK
        timestamptz reviewed_at
        text review_note
    }
    notifications {
        int id PK
        int user_id FK
        string type
        string message
        int related_report_id FK
        bool is_read
    }
    flags {
        int id PK
        int report_id FK
        int reporter_id FK
        text reason
    }
    audit_logs {
        int id PK
        int actor_id FK
        string action
        string entity_type
        int entity_id
        text reason
    }
```

**Indexes and constraints**

- `item_reports`: one index each on `type`, `status`, `moderation_status`, `category_id`, `location_id`, `event_date`, `created_at`.
- `claims`: indexes on `report_id` and `claimant_id`. A **partial unique index** `uq_claims_active_report_claimant` on `(report_id, claimant_id) WHERE status IN ('PENDING','APPROVED')` allows only one active claim per user per report.
- `flags`: unique `(report_id, reporter_id)`.
- `notifications`: composite index `(user_id, is_read)` for the unread inbox query.
- Constraint names follow the naming convention in `app/db/base.py`, so Alembic diffs stay stable.

## 5. Domain workflows

### 5.1 Report status

```mermaid
stateDiagram-v2
    [*] --> OPEN: POST /reports
    OPEN --> MATCHED: claim approved
    OPEN --> CLOSED: owner/staff closes
    MATCHED --> OPEN: owner/staff reopens
    MATCHED --> RESOLVED: handover confirmed
    MATCHED --> CLOSED: owner/staff closes
    RESOLVED --> OPEN: authorized reopen (spec)
    CLOSED --> OPEN: authorized reopen (spec)
```

`moderation_status` is a separate field that controls visibility. A `HIDDEN`
report returns **404** to anyone who is not its owner or staff.

### 5.2 Claim and handover

```mermaid
sequenceDiagram
    actor F as Finder (report owner)
    actor C as Claimant
    participant API as FastAPI
    participant DB as PostgreSQL

    F->>API: POST /reports {type: FOUND}
    API->>DB: INSERT item_reports (status OPEN)
    C->>API: GET /reports?q=wallet
    API-->>C: public list (no private fields)
    C->>API: POST /reports/{id}/claims {evidence_text}
    API->>API: FOUND? not own report? still active? no active claim?
    API->>DB: INSERT claims (PENDING)
    F->>API: GET /reports/{id}/claims
    API-->>F: claims with evidence (owner/staff only)
    F->>API: PATCH /reports/claims/{claim_id} {status: APPROVED}
    API->>DB: claim → APPROVED, other PENDING → REJECTED, report → MATCHED (one commit)
    F->>API: POST /reports/{id}/handover {claim_id, custody_type}
    API->>DB: report → RESOLVED, resolved_at = now()
```

**Business rules**

- Only `FOUND` reports can be claimed. You cannot claim your own report, or a `RESOLVED` or `CLOSED` report.
- A claim can only be approved or rejected while it is `PENDING`, and only by the report owner or staff.
- Approving one claim rejects all other pending claims in the same transaction.
- Approving a claim does **not** resolve the report. Resolving needs a separate handover call.

## 6. API surface

All paths are under `/api/v1`. Interactive docs: `/docs` (Swagger) and `/redoc`.

| Method | Path | Auth | Purpose | In code? |
|---|---|---|---|---|
| GET | `/health` | none | liveness + `SELECT 1` DB check | ✅ mounted |
| POST | `/auth/register` | none | create a `USER` account | ✅ mounted |
| POST | `/auth/login` | none | returns `{access_token, token_type}` | ✅ mounted |
| GET | `/auth/me`, `/users/me` | bearer | current profile | ✅ mounted |
| PATCH | `/users/me` | bearer | update `name`, `student_id` | ✅ mounted |
| GET | `/categories`, `/locations` | none | active reference data | ✅ mounted |
| POST | `/reports` | bearer | create report | ✅ mounted |
| GET | `/reports` | none | search: `q`, `type`, `category_id`, `location_id`, `status`, `page`, `page_size` | ✅ mounted |
| GET | `/reports/{id}` | optional | public view, or owner view for owner/staff | ✅ mounted |
| PATCH | `/reports/{id}` | owner/staff | edit while `OPEN`/`MATCHED` | ✅ mounted |
| PATCH | `/reports/{id}/status` | owner/staff | status transition | ✅ mounted |
| POST | `/reports/{id}/image` | owner/staff | multipart JPEG/PNG/WebP, ≤ `MAX_UPLOAD_MB` | ✅ mounted |
| POST / GET | `/reports/{id}/claims` | bearer / owner/staff | submit or list claims | ✅ mounted |
| PATCH | `/reports/claims/{claim_id}` | owner/staff | approve or reject | ✅ mounted |
| POST | `/reports/{id}/handover` | owner/staff | resolve via approved claim | ✅ mounted |
| GET | `/media/{key}` | none | uploaded images (static mount) | ✅ mounted |
| — | notifications, flags, `/admin/*` | — | Chunks 10–11 | not started |

**Error format.** Every error uses the same JSON shape:

```json
{"error": {"code": "NOT_FOUND", "message": "Report not found", "details": null}}
```

| Exception | HTTP | `code` |
|---|---|---|
| `ValidationAppError`, `RequestValidationError` | 422 | `VALIDATION_ERROR` |
| `UnauthorizedError` | 401 | `UNAUTHORIZED` |
| `ForbiddenError` | 403 | `FORBIDDEN` |
| `NotFoundError` | 404 | `NOT_FOUND` |
| `ConflictError` | 409 | `CONFLICT` |
| Starlette `HTTPException` (e.g. unknown route) | as raised | `HTTP_ERROR` |

**Pagination.** `GET /reports` returns `{items, total, page, page_size}`, with
`page_size` up to 100 and results newest first.

## 7. Security design

| Area | Design |
|---|---|
| Passwords | Argon2id via `pwdlib` `PasswordHash.recommended()`; policy: 8+ chars with a letter and a number |
| Tokens | HS256 JWT with `sub` (user id), `iat`, `exp` (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 60) |
| Session | stateless; suspended users are rejected on every request in `get_current_user` |
| Roles | `USER`, `MODERATOR`, `ADMIN`; guards are `require_staff` and `require_admin`; registration always creates `USER` |
| Privacy | `evidence_text` visible only to the report owner and staff; `student_id` and `password_hash` never public |
| Uploads | allowlisted MIME types, size cap enforced while streaming, random UUID filenames (no user-supplied paths) |
| Secrets | env vars only; `.env` is gitignored and only `.env.example` is committed |
| CORS | explicit `CORS_ORIGINS` list |
| Planned (Chunk 12) | rate limiting on login, register, and report creation; structured logs with redaction; request-id; security headers |

## 8. Configuration

| Variable | Default (dev) | Production requirement |
|---|---|---|
| `DATABASE_URL` | local compose DB | `db` container on EC2 (Level 1), or RDS endpoint with `sslmode=require` (Level 2) |
| `TEST_DATABASE_URL` | `lostfound_test` | CI only |
| `SECRET_KEY` | insecure placeholder | **must** be set: `openssl rand -hex 32` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | 30–60 |
| `UPLOAD_DIR` | `uploads` | persistent volume path, e.g. `/data/uploads` |
| `MAX_UPLOAD_MB` | 5 | keep aligned with the reverse proxy body limit |
| `CORS_ORIGINS` | localhost list | the production web origin only (native mobile apps don't need CORS) |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NAME` | sample values | used once by the seed script; change the password right after |

## 9. Current state and known gaps

Found while reviewing commit `16249b0` ("add report api"). Fix these before
the first real deployment.

### 9.1 Blocking

1. **CI never runs tests with tables.** The workflow doesn't run `alembic upgrade head` on the CI database, and `clean_database` skips missing tables, so DB-backed tests can't really work. See [CICD.md](CICD.md).

**Fixed on branch `fix/restore-auth-users` (commit `eec0a11`), not yet merged:** commit `16249b0` had deleted the auth and users code, un-mounted the auth, users, and reports routers, and cut `app/models/__init__.py` down to `User`. That last one meant Alembic autogenerate would have dropped every other table. The auth, users, router, and model-export files were restored from `44b215b`. All 14 endpoint paths are mounted again, `Base.metadata` holds all 8 tables, and pytest and ruff pass.

### 9.2 Spec drift (AGENTS.md vs code)

| Spec | Code today |
|---|---|
| `VARCHAR` + `CHECK` for status fields | migration uses native Postgres `ENUM` types (`userrole`, `reportstatus`, …) |
| `moderation_status` ∈ NORMAL / FLAGGED / HIDDEN | PENDING / APPROVED / FLAGGED / HIDDEN |
| `resolve` only via handover | `PATCH /status` allows MATCHED → RESOLVED directly |
| RESOLVED/CLOSED reopen to OPEN | RESOLVED → CLOSED only; no reopen |
| status body `{action: close \| reopen}` | body `{status: <ReportStatus>}` |
| `PATCH /claims/{id}/status`, `POST /claims/{id}/confirm-handover`, `GET /claims/mine` | `PATCH /reports/claims/{id}`, `POST /reports/{id}/handover`; no `mine`; no withdraw |
| default list excludes RESOLVED/CLOSED | default list includes every non-hidden status |
| `limit`/`offset` pagination | `page`/`page_size` |
| magic-byte image check | trusts the client's `Content-Type` header |
| single approval is race-safe (row lock) | no `SELECT … FOR UPDATE`; relies on the transaction alone |
| claimant can view own claim | `GET /reports/{id}/claims` is owner/staff only |

### 9.3 Operational

- The initial migration's `downgrade()` drops tables but not the native ENUM types it created (`userrole`, `reportstatus`, …), so `downgrade base` then `upgrade head` fails with `type ... already exists`. Switching to `VARCHAR` + `CHECK` (the spec) also fixes this.

- `app.mount("/media", StaticFiles(directory=...))` crashes at startup if `UPLOAD_DIR` doesn't exist. The container must create it.
- `SECRET_KEY` silently falls back to a known dev value. Make startup fail if it's unset or still the default outside development.
- There's no `Dockerfile` yet (Chunk 15). A proposed one is in [DEPLOYMENT.md](DEPLOYMENT.md).

## 10. Future evolution

- Move uploads to Amazon S3 behind a `StorageService` interface. That makes the API container stateless, and it's required for the ECS Fargate setup in [DEPLOYMENT.md §6](DEPLOYMENT.md#6-level-2-ecs-fargate--rds--s3-the-managed-setup).
- Add refresh tokens if 60-minute sessions feel short on mobile.
- Use Postgres full-text search (`tsvector` + GIN) if `ILIKE` gets slow.
- Add Sentry or OpenTelemetry once Chunk 12 logging is in place.
