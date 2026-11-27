"""Test fixtures: isolated in-memory SQLite DB per test, mock LLM, seeded users."""

import os

# Must be set before any app import: settings and engine are created at import time.
os.environ["MEDOPS_DATABASE_URL"] = "sqlite://"
os.environ["MEDOPS_ENVIRONMENT"] = "test"
os.environ["MEDOPS_LLM_PROVIDER"] = "mock"
os.environ["MEDOPS_JWT_SECRET"] = "test-secret-not-for-production-use-0123456789"

from collections.abc import Iterator  # noqa: E402
from datetime import UTC, datetime, time, timedelta  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.identity.models import Role, User  # noqa: E402

PASSWORD = "Test-Password-123"


@pytest.fixture(autouse=True)
def _fresh_schema() -> Iterator[None]:
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _make_user(db: Session, email: str, role: Role) -> User:
    user = User(
        email=email,
        full_name=email.split("@")[0],
        role=role,
        hashed_password=hash_password(PASSWORD),
    )
    db.add(user)
    db.commit()
    return user


def _token(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def admin_headers(client: TestClient, db: Session) -> dict[str, str]:
    _make_user(db, "admin@test.example", Role.ADMIN)
    return _token(client, "admin@test.example")


@pytest.fixture
def staff_headers(client: TestClient, db: Session) -> dict[str, str]:
    _make_user(db, "staff@test.example", Role.STAFF)
    return _token(client, "staff@test.example")


@pytest.fixture
def provider_headers(client: TestClient, db: Session) -> dict[str, str]:
    _make_user(db, "doc@test.example", Role.PROVIDER)
    return _token(client, "doc@test.example")


def future_weekday_at(hour: int, minute: int = 0, days_ahead: int = 7) -> datetime:
    """A weekday at least `days_ahead` days in the future, at the given UTC time."""
    day = datetime.now(UTC).date() + timedelta(days=days_ahead)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime.combine(day, time(hour=hour, minute=minute), tzinfo=UTC)
