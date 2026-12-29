"""Shared dependencies: pagination and the role checks."""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, asc, select

# Role checks live in auth.py; require_admin_key is the old name of the admin check.
from auth import SERVICE_USER as ADMIN_USER
from auth import (
    Principal,
    current_user,
    require_admin,
    require_curator,
    require_role,
    require_viewer,
)


def get_paginated_query(
    model: Any,
    filters: list[Any] | None,
    limit: int,
    cursor: int | None,
):
    """Construct a SQLAlchemy select with cursor pagination."""
    stmt = select(model)
    if filters:
        stmt = stmt.where(and_(*filters))
    # Cursor: select records with id > cursor for monotonic ordering
    if cursor is not None:
        stmt = stmt.where(model.id > cursor)
    stmt = stmt.order_by(asc(model.id)).limit(limit + 1)
    return stmt


require_admin_key = require_admin

__all__ = [
    "ADMIN_USER",
    "Principal",
    "current_user",
    "get_paginated_query",
    "require_admin",
    "require_admin_key",
    "require_curator",
    "require_role",
    "require_viewer",
]
