# Campus Lost & Found - Backend

Backend service for the "Campus Lost & Found" mobile application, built with FastAPI, PostgreSQL, and SQLAlchemy 2.x, managed by `uv`.

## Tech Stack

- **Runtime:** Python 3.12
- **Package Manager & Tooling:** [uv](https://docs.astral.sh/uv/)
- **Framework:** FastAPI, Pydantic v2, pydantic-settings
- **Database & ORM:** PostgreSQL 16, SQLAlchemy 2.x (psycopg v3 sync)
- **Testing & Quality:** pytest, httpx, ruff

## Project Structure

```
backend/
├── app/
│   ├── main.py
│   ├── core/            # config.py, security.py, errors.py, logging.py
│   ├── api/v1/          # versioned feature modules
│   │   ├── auth/        # controllers.py, schemas.py, services.py, models.py
│   │   ├── users/       # controllers.py, schemas.py, services.py, models.py
│   │   └── health/      # controllers.py, schemas.py, services.py, models.py
│   ├── models/          # compatibility exports for Alembic metadata
│   ├── db/              # base.py, session.py
│   └── dependencies/    # auth, db, role dependencies
├── alembic/             # reviewed database migration revisions
├── docker/              # docker helpers and init scripts
├── tests/               # pytest test suite
├── uploads/             # local image storage (gitignored)
├── pyproject.toml       # project dependencies and tool configs
├── docker-compose.yml   # PostgreSQL dev container
├── .env.example         # example environment variables
├── PROGRESS.md          # chunk progression checklist
└── README.md
```

Each API feature keeps its HTTP controllers, Pydantic schemas, business
services, and SQLAlchemy models together. Controllers handle transport concerns
only; services own business logic and database operations. Pydantic models are
used for request validation and response serialization, while SQLAlchemy models
remain internal persistence objects.

## Getting Started

### 1. Prerequisites

- Python 3.12+
- `uv` package manager (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Docker & Docker Compose

### 2. Setup Environment

```bash
cp .env.example .env
uv sync
```

### 3. Start Database

```bash
docker compose up -d
```

### 4. Database setup and migrations

```bash
# Create a migration from model changes:
uv run alembic revision --autogenerate -m "describe the change"

# Review the generated file, then apply migrations:
uv run alembic upgrade head
```

Alembic compares SQLAlchemy models with the configured PostgreSQL database and
applies reviewed migration files. The application itself never changes the
database schema at startup.

To check whether the database matches the current migration head, run
`uv run alembic check` manually after migrations have been applied.

The current model metadata covers users, reference data, reports, claims,
notifications, flags, and audit logs. After reviewing the model changes, create
and apply the initial revision:

```bash
uv run alembic revision --autogenerate -m "create initial schema"
uv run alembic upgrade head
```

The application does not create tables at startup.

### 5. Start Development Server

```bash
uv run uvicorn app.main:app --reload
```

### 6. Run Tests & Linter

```bash
uv run pytest
uv run ruff check .
uv run ruff format . --check
```

### 7. Continuous Integration

The [backend workflow](./.github/workflows/backend.yml) runs for pushes and
pull requests that change the backend. It:

1. Starts a PostgreSQL 16 service for the test suite.
2. Installs Python 3.12 and the locked dependencies with `uv`.
3. Checks formatting and runs Ruff.
4. Runs the pytest suite against the PostgreSQL service.
5. Compiles the application and imports the FastAPI app as a build smoke check.

The build check compiles and imports the service because this project is an
application (`package = false` in `pyproject.toml`) rather than a distributable
Python package.
