"""Embedding vector column that works on PostgreSQL (pgvector) and SQLite (JSON).

Why not the `pgvector` Python package? It pulls in numpy and returns numpy arrays.
psycopg already sends a "[1,2,3]" string straight into a `vector` column and returns
vectors as strings (verified against pgvector 0.8.7), so a tiny type is enough.
"""

import math
from collections.abc import Sequence

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql.base import ischema_names as postgresql_ischema_names
from sqlalchemy.types import TypeDecorator, UserDefinedType


def to_vector_literal(values: Sequence[float]) -> str:
    """[0.1, 0.2] -> "[0.1,0.2]" (pgvector's text format)."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


def parse_vector_literal(text: str) -> list[float]:
    return [float(v) for v in text.strip("[]").split(",")] if text.strip("[]") else []


class PgVector(UserDefinedType):
    """PostgreSQL `vector(n)` from the pgvector extension."""

    cache_ok = True

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim

    def get_col_spec(self, **kw) -> str:
        return f"VECTOR({self.dim})" if self.dim else "VECTOR"

    def bind_processor(self, dialect):
        def process(value):
            return None if value is None else to_vector_literal(value)

        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            if value is None:
                return None
            return parse_vector_literal(value) if isinstance(value, str) else list(value)

        return process


# Teach SQLAlchemy's PostgreSQL reflection about `vector(n)`. Without this, reflected
# columns become NullType and the migration drift test silently skips comparing them.
postgresql_ischema_names["vector"] = PgVector


class EmbeddingVector(TypeDecorator):
    """`vector(dim)` on PostgreSQL, JSON list on SQLite; validates the dimension."""

    impl = JSON
    cache_ok = True

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PgVector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if len(value) != self.dim:
            raise ValueError(f"embedding has {len(value)} dimensions, column expects {self.dim}")
        return [float(v) for v in value]

    def process_result_value(self, value, dialect):
        return None if value is None else [float(v) for v in value]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Used on SQLite (and in tests); PostgreSQL computes 1 - (a <=> b) itself."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
