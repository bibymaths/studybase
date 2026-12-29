"""Studies: list and soft-delete."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import audit
import models
import schemas
from database import get_session
from deps import Principal, get_paginated_query, require_admin

router = APIRouter()


@router.get("/studies", response_model=dict[str, Any])
async def list_studies(
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Return a paginated list of active (non-deleted) studies."""
    filters = [models.Study.is_deleted.is_(False)]
    stmt = get_paginated_query(models.Study, filters, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.Study.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.delete("/studies/{study_id}", response_model=dict[str, Any])
async def delete_study(
    study_id: int,
    user: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Soft-delete a study by setting is_deleted=True."""
    stmt = select(models.Study).where(
        models.Study.id == study_id,
        models.Study.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    study = result.scalar_one_or_none()
    if study is None:
        raise HTTPException(status_code=404, detail="Study not found")
    old_state = audit.snapshot(study)
    study.is_deleted = True
    study.updated_at = datetime.now(UTC).replace(tzinfo=None)
    await audit.record(
        session,
        table_name="studies",
        record_id=study.id,
        operation="DELETE",
        user_id=user.username,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": study_id}
