"""Samples, features and measurements."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import audit
import models
import schemas
from database import get_session
from deps import Principal, get_paginated_query, require_admin

router = APIRouter()


@router.get("/samples", response_model=dict[str, Any])
async def list_samples(
    dataset_id: int | None = Query(None, description="Filter by dataset ID"),
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    filters = []
    if dataset_id is not None:
        filters.append(models.Sample.dataset_id == dataset_id)
    stmt = get_paginated_query(models.Sample, filters, limit, cursor).options(
        selectinload(models.Sample.timepoint)
    )
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.Sample.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.get("/features", response_model=dict[str, Any])
async def list_features(
    dataset_id: int | None = Query(None, description="Filter by dataset ID"),
    feature_type: str | None = Query(None),
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    filters = []
    if dataset_id is not None:
        filters.append(models.Feature.dataset_id == dataset_id)
    if feature_type is not None:
        filters.append(models.Feature.feature_type == feature_type)
    stmt = get_paginated_query(models.Feature, filters, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.Feature.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.get("/measurements", response_model=dict[str, Any])
async def list_measurements(
    sample_id: int | None = Query(None),
    feature_id: int | None = Query(None),
    limit: int = Query(100, gt=0, le=1000),
    cursor: int | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    filters = [models.Measurement.is_deleted.is_(False)]
    if sample_id is not None:
        filters.append(models.Measurement.sample_id == sample_id)
    if feature_id is not None:
        filters.append(models.Measurement.feature_id == feature_id)
    stmt = get_paginated_query(models.Measurement, filters, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.Measurement.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.delete("/measurements/{measurement_id}", response_model=dict[str, Any])
async def delete_measurement(
    measurement_id: int,
    user: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Soft-delete a measurement by setting is_deleted=True."""
    stmt = select(models.Measurement).where(
        models.Measurement.id == measurement_id,
        models.Measurement.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    measurement = result.scalar_one_or_none()
    if measurement is None:
        raise HTTPException(status_code=404, detail="Measurement not found")
    old_state = audit.snapshot(measurement)
    measurement.is_deleted = True
    await audit.record(
        session,
        table_name="measurements",
        record_id=measurement.id,
        operation="DELETE",
        user_id=user.username,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": measurement_id}
