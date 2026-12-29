"""Audit log."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

import models
import schemas
from database import get_session
from deps import Principal, get_paginated_query, require_curator

router = APIRouter()


@router.get("/audit-logs", response_model=dict[str, Any])
async def list_audit_logs(
    table_name: str | None = Query(None, description="Filter by table name"),
    record_id: int | None = Query(None, description="Filter by record ID"),
    limit: int = Query(50, gt=0, le=200),
    cursor: int | None = Query(None),
    _: Principal = Depends(require_curator),
    session: AsyncSession = Depends(get_session),
):
    """Return a paginated list of audit log entries (admin only)."""
    filters: list[Any] = []
    if table_name is not None:
        filters.append(models.AuditLog.table_name == table_name)
    if record_id is not None:
        filters.append(models.AuditLog.record_id == record_id)
    stmt = get_paginated_query(models.AuditLog, filters if filters else None, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.AuditLog.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }
