"""PostgreSQL extensions + database-level appointment overlap guard

Adds two exclusion constraints so the DATABASE refuses overlapping *scheduled*
appointments for the same provider or the same patient, even if application
code is bypassed or two transactions race:

    EXCLUDE USING gist (provider_id WITH =, tsrange(start_at, end_at, '[)') WITH &&)
        WHERE (status = 'scheduled')

- `=` on provider_id needs btree_gist (GiST support for scalar types like uuid).
- tsrange(..., '[)') is half-open, so back-to-back slots do not conflict.
- The partial WHERE means cancelled / completed rows never block a slot.

Also enables pgvector, used by the RAG knowledge base in Milestone 4.

SQLite has no exclusion constraints: on SQLite this migration is a no-op and the
service-level overlap check (under the provider row lock) is the only guard.

Revision ID: b7e2c91d4a10
Revises: 855716ff9d88
Create Date: 2026-11-27 19:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7e2c91d4a10"
down_revision: str | Sequence[str] | None = "855716ff9d88"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINTS = {
    "ex_appointments_provider_no_overlap": "provider_id",
    "ex_appointments_patient_no_overlap": "patient_id",
}


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    for name, column in CONSTRAINTS.items():
        # Fails loudly if existing data already overlaps - fix the data, don't skip this.
        op.execute(
            f"""
            ALTER TABLE appointments ADD CONSTRAINT {name}
            EXCLUDE USING gist (
                {column} WITH =,
                tsrange(start_at, end_at, '[)') WITH &&
            ) WHERE (status = 'scheduled')
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for name in CONSTRAINTS:
        op.execute(f"ALTER TABLE appointments DROP CONSTRAINT IF EXISTS {name}")
    # Extensions are left installed: other objects may depend on them.
