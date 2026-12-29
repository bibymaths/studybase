"""Datasets and their versions."""

from __future__ import annotations

from collections import deque
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import audit
import models
import schemas
from database import get_session
from deps import Principal, get_paginated_query, require_admin, require_curator

router = APIRouter()


@router.get("/datasets", response_model=dict[str, Any])
async def list_datasets(
    study_id: int | None = Query(None, description="Filter by study ID"),
    version_tag: str | None = Query(None, description="Filter by version tag (e.g. v1, v2)"),
    include_archived: bool = Query(False, description="Include archived (non-latest) versions"),
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    filters = [models.Dataset.is_deleted.is_(False)]
    if study_id is not None:
        filters.append(models.Dataset.study_id == study_id)
    if version_tag is not None:
        filters.append(models.Dataset.version_tag == version_tag)
    elif not include_archived:
        filters.append(models.Dataset.is_archived.is_(False))
    stmt = get_paginated_query(models.Dataset, filters, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.Dataset.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.get("/datasets/{dataset_id}", response_model=dict[str, Any])
async def get_dataset(
    dataset_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Return a single dataset including its QC metrics."""
    stmt = select(models.Dataset).where(
        models.Dataset.id == dataset_id,
        models.Dataset.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    dataset = result.scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return schemas.DatasetDetail.model_validate(dataset).model_dump()


@router.get("/datasets/{dataset_id}/versions", response_model=dict[str, Any])
async def list_dataset_versions(
    dataset_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Return all versions of the dataset family that includes dataset_id.

    This resolves the root (v1) ancestor and then returns every Dataset record
    sharing the same lineage, ordered by version number.
    """
    # Load the requested dataset first so we can walk up to the root.
    stmt = select(models.Dataset).where(
        models.Dataset.id == dataset_id,
        models.Dataset.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    dataset = result.scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    # Walk up the previous_version_id chain to find the root (v1) ancestor,
    # collecting each ancestor along the way.
    versions_map: dict[int, models.Dataset] = {dataset.id: dataset}
    current = dataset
    while current.previous_version_id is not None:
        if current.previous_version_id in versions_map:
            raise HTTPException(
                status_code=500,
                detail="Corrupted version lineage: cycle detected",
            )
        prev_stmt = select(models.Dataset).where(
            models.Dataset.id == current.previous_version_id,
            models.Dataset.is_deleted.is_(False),
        )
        prev_result = await session.execute(prev_stmt)
        prev = prev_result.scalar_one_or_none()
        if prev is None:
            raise HTTPException(
                status_code=500,
                detail="Corrupted version lineage: broken chain",
            )
        versions_map[prev.id] = prev
        current = prev

    # `current` is now the root. Walk down from the root using level-batched
    # IN queries (one query per depth level) so the full chain is fetched in
    # O(depth) round-trips rather than O(n).
    frontier: deque[int] = deque([current.id])
    while frontier:
        current_ids = list(frontier)
        frontier.clear()
        child_stmt = select(models.Dataset).where(
            models.Dataset.previous_version_id.in_(current_ids),
            models.Dataset.is_deleted.is_(False),
        )
        child_result = await session.execute(child_stmt)
        children = child_result.scalars().all()
        for child in children:
            if child.id not in versions_map:
                versions_map[child.id] = child
                frontier.append(child.id)

    all_versions = sorted(versions_map.values(), key=lambda d: d.version)
    return {
        # Use schemas.Dataset (not DatasetDetail) to omit dataset_qc_metrics,
        # which can be large and does not belong in a list-style response.
        "data": [schemas.Dataset.model_validate(v).model_dump() for v in all_versions],
    }


@router.post("/datasets/{dataset_id}/new-version", response_model=dict[str, Any])
async def create_dataset_version(
    dataset_id: int,
    user: Principal = Depends(require_curator),
    session: AsyncSession = Depends(get_session),
):
    """Create a new version of an existing dataset.

    - Inherits descriptive metadata (study_id, name, description, modality,
      time_unit) from the current (non-archived) dataset.
    - Resets status and dataset_qc_metrics to NULL so they accurately reflect
      the new (initially empty) dataset rather than the previous version's data.
    - Increments the version number and updates the version_tag (e.g. v2, v3).
    - Marks the current dataset as archived.
    - The new dataset starts with no samples, features, or measurements so the
      curator can upload a corrected matrix without overwriting historical data.

    Returns the newly created dataset record.
    """
    stmt = select(models.Dataset).where(
        models.Dataset.id == dataset_id,
        models.Dataset.is_deleted.is_(False),
        models.Dataset.is_archived.is_(False),
    )
    result = await session.execute(stmt)
    current = result.scalar_one_or_none()
    if current is None:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found or already archived",
        )

    new_version = current.version + 1
    new_dataset = models.Dataset(
        study_id=current.study_id,
        name=current.name,
        description=current.description,
        modality=current.modality,
        time_unit=current.time_unit,
        status=None,
        dataset_qc_metrics=None,
        version=new_version,
        version_tag=f"v{new_version}",
        is_archived=False,
        previous_version_id=current.id,
        created_at=datetime.now(UTC).replace(tzinfo=None),
        updated_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(new_dataset)

    # Archive the current version.
    old_state = audit.snapshot(current)
    current.is_archived = True
    current.updated_at = datetime.now(UTC).replace(tzinfo=None)

    try:
        await session.flush()
        await audit.record(
            session,
            table_name="datasets",
            record_id=current.id,
            operation="UPDATE",
            user_id=user.username,
            old_data=old_state,
            new_data=audit.snapshot(current),
        )
        await audit.record(
            session,
            table_name="datasets",
            record_id=new_dataset.id,
            operation="INSERT",
            user_id=user.username,
            new_data=audit.snapshot(new_dataset),
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=409,
            detail="A new version of this dataset already exists",
        )
    await session.refresh(new_dataset)
    return schemas.DatasetDetail.model_validate(new_dataset).model_dump()


@router.delete("/datasets/{dataset_id}", response_model=dict[str, Any])
async def delete_dataset(
    dataset_id: int,
    user: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Soft-delete a dataset by setting is_deleted=True."""
    stmt = select(models.Dataset).where(
        models.Dataset.id == dataset_id,
        models.Dataset.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    dataset = result.scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    old_state = audit.snapshot(dataset)
    dataset.is_deleted = True
    dataset.updated_at = datetime.now(UTC).replace(tzinfo=None)
    await audit.record(
        session,
        table_name="datasets",
        record_id=dataset.id,
        operation="DELETE",
        user_id=user.username,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": dataset_id}
