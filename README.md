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
│   ├── api/v1/          # router.py, endpoints/
│   ├── models/          # SQLAlchemy models
│   ├── schemas/         # Pydantic request/response schemas
│   ├── services/        # business rules, status transitions, permissions
│   ├── repositories/    # DB queries
│   ├── db/              # base.py, session.py
│   └── dependencies/    # auth, db, role dependencies
├── docker/              # docker helpers and init scripts
├── tests/               # pytest test suite
├── uploads/             # local image storage (gitignored)
├── pyproject.toml       # project dependencies and tool configs
├── docker-compose.yml   # PostgreSQL dev container
├── .env.example         # example environment variables
├── PROGRESS.md          # chunk progression checklist
└── README.md
```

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
