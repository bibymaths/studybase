"""Column types shared by the core models and the packs' models."""

from __future__ import annotations

from sqlalchemy import JSON, BigInteger, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB as _PG_JSONB
from sqlalchemy.dialects.postgresql import TSVECTOR as _PG_TSVECTOR

# Use BIGINT on PostgreSQL, INTEGER on other engines (e.g., SQLite for tests).
PK_TYPE = BigInteger().with_variant(Integer, "sqlite")
FK_TYPE = BigInteger().with_variant(Integer, "sqlite")

# Use JSONB on PostgreSQL (better indexing/operators), fall back to JSON on SQLite.
# none_as_null: a Python None is stored as SQL NULL, not as the JSON literal
# 'null', so a missing value stays missing (and ``IS NULL`` finds it).
JSONB = _PG_JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite")

# Use TSVECTOR on PostgreSQL for full-text search, fall back to Text on SQLite.
TSVECTOR = _PG_TSVECTOR().with_variant(Text, "sqlite")
