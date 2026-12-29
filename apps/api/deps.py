"""Shared dependencies: pagination and the admin check."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, asc, select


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


_http_bearer = HTTPBearer(auto_error=False)


#: The user recorded in the audit log for requests made with the admin key.
ADMIN_USER = "admin"


async def require_admin_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(_http_bearer),
) -> str:
    """Require the admin bearer token; return the acting user's id.

    The expected token is read from ``ADMIN_API_KEY`` (see ``config.Settings``).

    * Not configured on the server: **403**, so admin routes are never exposed
      on an unconfigured deployment.
    * No token sent: **401** with ``WWW-Authenticate: Bearer``.
    * Wrong token: **403**.
    """
    from config import get_settings

    settings = get_settings()
    if not settings.admin_api_key:
        raise HTTPException(
            status_code=403,
            detail="Admin API key is not configured on this server.",
        )
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Missing admin API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not secrets.compare_digest(credentials.credentials, settings.admin_api_key):
        raise HTTPException(status_code=403, detail="Invalid admin API key.")
    return ADMIN_USER
