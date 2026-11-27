"""Migrations are code too: they must apply, roll back, and match the ORM models."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.core.database import Base, engine
from tests.conftest import IS_POSTGRES, alembic_config, requires_postgres, run_alembic


def test_database_is_at_head_revision():
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    with engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == head


def test_models_and_migrations_have_no_drift():
    """If someone edits a model but forgets a migration, this fails."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_downgrade_to_base_and_back():
    run_alembic(command.downgrade, "base")
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    run_alembic(command.upgrade, "head")
    assert {t.name for t in Base.metadata.sorted_tables} <= set(inspect(engine).get_table_names())


@requires_postgres
def test_postgres_extensions_and_exclusion_constraints_exist():
    assert IS_POSTGRES
    with engine.connect() as conn:
        exts = set(conn.scalars(text("SELECT extname FROM pg_extension")))
        constraints = set(
            conn.scalars(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'appointments'::regclass AND contype = 'x'"
                )
            )
        )
    assert {"btree_gist", "vector"} <= exts
    assert constraints == {
        "ex_appointments_provider_no_overlap",
        "ex_appointments_patient_no_overlap",
    }
