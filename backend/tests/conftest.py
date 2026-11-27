"""Test fixtures.

Database selection:
- default: in-memory SQLite (no infrastructure, fast)
- PostgreSQL: set MEDOPS_TEST_DATABASE_URL, e.g.
  postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test

Either way the schema is built by running the real Alembic migrations once per
session (so migrations are tested too), and every table is emptied after each test.
"""

import os

# Must be set before any app import: settings and engine are created at import time.
TEST_DATABASE_URL = os.environ.get("MEDOPS_TEST_DATABASE_URL", "sqlite://")
os.environ["MEDOPS_DATABASE_URL"] = TEST_DATABASE_URL
os.environ["MEDOPS_ENVIRONMENT"] = "test"
os.environ["MEDOPS_LLM_PROVIDER"] = "mock"
os.environ["MEDOPS_JWT_SECRET"] = "test-secret-not-for-production-use-0123456789"

from collections.abc import Iterator  # noqa: E402
from datetime import UTC, datetime, time, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.identity.models import Role, User  # noqa: E402

PASSWORD = "Test-Password-123"
BACKEND_DIR = Path(__file__).resolve().parents[1]
IS_POSTGRES = engine.dialect.name == "postgresql"

requires_postgres = pytest.mark.skipif(
    not IS_POSTGRES, reason="needs PostgreSQL (set MEDOPS_TEST_DATABASE_URL)"
)


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["configure_logger"] = False  # keep pytest's logging setup
    return cfg


def run_alembic(fn, *args) -> None:
    """Run an Alembic command on the test engine's connection (works for :memory: SQLite)."""
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        fn(cfg, *args)


@pytest.fixture(scope="session", autouse=True)
def _migrated_schema() -> Iterator[None]:
    if IS_POSTGRES:
        # Safety: this fixture drops the whole schema. Check the database the engine is
        # ACTUALLY connected to, not the URL we intended to configure (MISTAKES.md M-008).
        db_name = engine.url.database or ""
        if not db_name.endswith("_test") or make_url(TEST_DATABASE_URL).database != db_name:
            pytest.exit(f"refusing to reset non-test database {db_name!r}", returncode=2)
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
    run_alembic(command.upgrade, "head")
    yield


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> None:
    from app.core.ratelimit import reset_all

    reset_all()


@pytest.fixture(autouse=True)
def _empty_tables() -> Iterator[None]:
    yield
    with engine.begin() as conn:
        if IS_POSTGRES:
            names = ", ".join(t.name for t in Base.metadata.sorted_tables)
            conn.execute(text(f"TRUNCATE {names} CASCADE"))
        else:
            for table in reversed(Base.metadata.sorted_tables):  # children before parents
                conn.execute(table.delete())


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def make_user(db: Session, email: str, role: Role) -> User:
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
    make_user(db, "admin@test.example", Role.ADMIN)
    return _token(client, "admin@test.example")


@pytest.fixture
def staff_headers(client: TestClient, db: Session) -> dict[str, str]:
    make_user(db, "staff@test.example", Role.STAFF)
    return _token(client, "staff@test.example")


@pytest.fixture
def provider_headers(client: TestClient, db: Session) -> dict[str, str]:
    make_user(db, "doc@test.example", Role.PROVIDER)
    return _token(client, "doc@test.example")


@pytest.fixture
def knowledge(db: Session):
    """The real knowledge_base/ folder, ingested with the deterministic mock embeddings."""
    from app.core.config import get_settings
    from app.llm.mock import MockLLMProvider
    from app.modules.knowledge.service import ingest_directory

    return ingest_directory(db, Path(get_settings().knowledge_dir), MockLLMProvider())


def future_weekday_at(hour: int, minute: int = 0, days_ahead: int = 7) -> datetime:
    """A weekday at least `days_ahead` days in the future, at the given UTC time."""
    day = datetime.now(UTC).date() + timedelta(days=days_ahead)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime.combine(day, time(hour=hour, minute=minute), tzinfo=UTC)
