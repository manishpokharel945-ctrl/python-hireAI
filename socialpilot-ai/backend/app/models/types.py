"""Dialect-compatible SQLAlchemy column types (PostgreSQL native + SQLite test support)."""

from sqlalchemy import JSON, Uuid
from sqlalchemy.dialects.postgresql import JSONB

# Native UUID on PostgreSQL, CHAR(32) on SQLite
GUID = Uuid(as_uuid=True)

# Native JSONB on PostgreSQL, JSON on SQLite
JSONType = JSON().with_variant(JSONB(), "postgresql")

# Native pgvector Vector(1536) on PostgreSQL, JSON float array on SQLite
try:
    from pgvector.sqlalchemy import Vector
    VectorType = JSON().with_variant(Vector(1536), "postgresql")
except ImportError:
    VectorType = JSON()
