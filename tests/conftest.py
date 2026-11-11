from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.session import get_db
from app.main import app

test_engine = create_engine(settings.test_database_url, pool_pre_ping=True)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    try:
        with test_engine.begin() as connection:
            tables = inspect(connection).get_table_names()
            if tables:
                quoted_tables = ", ".join(f'"{table}"' for table in tables)
                connection.execute(
                    text(f"TRUNCATE TABLE {quoted_tables} RESTART IDENTITY CASCADE")
                )
    except OperationalError:
        pass
    yield


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    with Session(test_engine) as session:
        yield session


@pytest.fixture
def override_db() -> Generator[None, None, None]:
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def api_client() -> Generator[TestClient, None, None]:
    """TestClient whose requests use the test database (never the dev DB)."""

    def get_test_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = get_test_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
