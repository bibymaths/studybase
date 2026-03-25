"""
FastAPI application entry point.

This module wires up the API endpoints, dependency injection and
background job execution. Endpoints implement cursor‑based pagination
and simple filtering to expose the relational data stored in
PostgreSQL. Sequence alignment jobs are processed asynchronously.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, List, Dict, Any

from pathlib import Path
from fastapi.responses import FileResponse
from fastapi import FastAPI, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import select, and_, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from collections import defaultdict

import jobs
import models
import schemas
from database import get_session

app = FastAPI(title="Bioinformatics Platform API", version="0.1.0")


def get_paginated_query(
        model: Any,
        filters: List[Any] | None,
        limit: int,
        cursor: Optional[int],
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


@app.get("/studies", response_model=Dict[str, Any])
async def list_studies(
        limit: int = Query(50, gt=0, le=100),
        cursor: Optional[int] = Query(None),
        session: AsyncSession = Depends(get_session),
):
    """Return a paginated list of studies."""
    stmt = get_paginated_query(models.Study, None, limit, cursor)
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


@app.get("/datasets", response_model=Dict[str, Any])
async def list_datasets(
        study_id: Optional[int] = Query(None, description="Filter by study ID"),
        limit: int = Query(50, gt=0, le=100),
        cursor: Optional[int] = Query(None),
        session: AsyncSession = Depends(get_session),
):
    filters = []
    if study_id is not None:
        filters.append(models.Dataset.study_id == study_id)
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


@app.get("/samples", response_model=Dict[str, Any])
async def list_samples(
        dataset_id: Optional[int] = Query(None, description="Filter by dataset ID"),
        limit: int = Query(50, gt=0, le=100),
        cursor: Optional[int] = Query(None),
        session: AsyncSession = Depends(get_session),
):
    filters = []
    if dataset_id is not None:
        filters.append(models.Sample.dataset_id == dataset_id)
    stmt = get_paginated_query(models.Sample, filters, limit, cursor).options(selectinload(models.Sample.timepoint))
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


@app.get("/features", response_model=Dict[str, Any])
async def list_features(
        dataset_id: Optional[int] = Query(None, description="Filter by dataset ID"),
        feature_type: Optional[str] = Query(None),
        limit: int = Query(50, gt=0, le=100),
        cursor: Optional[int] = Query(None),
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


@app.get("/measurements", response_model=Dict[str, Any])
async def list_measurements(
        sample_id: Optional[int] = Query(None),
        feature_id: Optional[int] = Query(None),
        limit: int = Query(100, gt=0, le=1000),
        cursor: Optional[int] = Query(None),
        session: AsyncSession = Depends(get_session),
):
    filters = []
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

@app.get("/datasets/{dataset_id}/matrix", response_model=Dict[str, Any])
async def get_dataset_matrix(
    dataset_id: int,
    measurement_type: Optional[str] = Query(None),
    limit_features: int = Query(50, gt=0, le=500),
    session: AsyncSession = Depends(get_session),
):
    # get samples in dataset
    sample_stmt = (
        select(models.Sample)
        .where(models.Sample.dataset_id == dataset_id)
        .order_by(models.Sample.id)
    )
    sample_result = await session.execute(sample_stmt)
    samples = sample_result.scalars().all()

    if not samples:
        return {
            "dataset_id": dataset_id,
            "samples": [],
            "features": [],
            "rows": [],
            "summary": {
                "n_samples": 0,
                "n_features": 0,
                "n_measurements": 0,
            },
        }

    sample_ids = [s.id for s in samples]

    # get measurements joined with features
    meas_stmt = (
        select(
            models.Measurement.sample_id,
            models.Measurement.value,
            models.Measurement.measurement_type,
            models.Feature.id.label("feature_id"),
            models.Feature.name.label("feature_name"),
            models.Feature.feature_type.label("feature_type"),
        )
        .join(models.Feature, models.Measurement.feature_id == models.Feature.id)
        .where(models.Measurement.sample_id.in_(sample_ids))
    )

    if measurement_type:
        meas_stmt = meas_stmt.where(models.Measurement.measurement_type == measurement_type)

    meas_stmt = meas_stmt.order_by(models.Feature.id, models.Measurement.sample_id)

    meas_result = await session.execute(meas_stmt)
    measurements = meas_result.all()

    if not measurements:
        return {
            "dataset_id": dataset_id,
            "samples": [{"id": s.id, "name": s.name} for s in samples],
            "features": [],
            "rows": [],
            "summary": {
                "n_samples": len(samples),
                "n_features": 0,
                "n_measurements": 0,
            },
        }

    # preserve feature order, then optionally truncate preview
    feature_seen = []
    feature_meta = {}
    for m in measurements:
        if m.feature_id not in feature_meta:
            feature_seen.append(m.feature_id)
            feature_meta[m.feature_id] = {
                "id": m.feature_id,
                "name": m.feature_name,
                "feature_type": m.feature_type,
            }

    feature_seen = feature_seen[:limit_features]
    feature_set = set(feature_seen)

    matrix = defaultdict(dict)
    measurement_count = 0

    for m in measurements:
        if m.feature_id in feature_set:
            matrix[m.feature_id][m.sample_id] = m.value
            measurement_count += 1

    rows = []
    for fid in feature_seen:
        row = {
            "feature_id": fid,
            "feature_name": feature_meta[fid]["name"],
            "feature_type": feature_meta[fid]["feature_type"],
            "values": [
                matrix[fid].get(s.id) for s in samples
            ],
        }
        rows.append(row)

    return {
        "dataset_id": dataset_id,
        "samples": [{"id": s.id, "name": s.name} for s in samples],
        "features": [feature_meta[fid] for fid in feature_seen],
        "rows": rows,
        "summary": {
            "n_samples": len(samples),
            "n_features": len(feature_seen),
            "n_measurements": measurement_count,
        },
    }

@app.post("/jobs", response_model=schemas.Job)
async def create_job(
        job_req: schemas.JobCreate,
        background_tasks: BackgroundTasks,
        session: AsyncSession = Depends(get_session),
):
    if job_req.job_type not in {"global_alignment", "local_alignment", "lcs"}:
        raise HTTPException(status_code=400, detail="Invalid job_type")

    job = await jobs.enqueue_alignment_job(
        session=session,
        background_tasks=background_tasks,
        dataset_id=job_req.dataset_id,
        job_type=job_req.job_type,
        seq_a=job_req.input_sequence_a,
        seq_b=job_req.input_sequence_b,
        params=job_req.params,
    )
    await session.refresh(job)
    return schemas.Job.model_validate(job)


@app.get("/jobs/{job_id}", response_model=schemas.JobDetail)
async def get_job(
        job_id: int,
        session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(models.Job)
        .where(models.Job.id == job_id)
        .options(selectinload(models.Job.logs))
    )
    result = await session.execute(stmt)
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    base = schemas.Job.model_validate(job).model_dump()
    base["logs"] = [
        {
            "timestamp": log.log_timestamp,
            "level": log.level,
            "message": log.message,
        }
        for log in job.logs
    ]

    return schemas.JobDetail(**base)

@app.get("/files/{file_id}")
async def get_file(
    file_id: int,
    session: AsyncSession = Depends(get_session),
):
    stmt = select(models.File).where(models.File.id == file_id)
    result = await session.execute(stmt)
    file_record = result.scalar_one_or_none()

    if not file_record:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = Path(file_record.path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=str(file_path),
        media_type=file_record.file_type or "application/octet-stream",
        filename=file_path.name,
        headers={"Content-Disposition": f'attachment; filename="{file_path.name}"'},
    )

@app.post("/search", response_model=Dict[str, Any])
async def search(
        query: Dict[str, Any],
        session: AsyncSession = Depends(get_session),
):
    """Generic search endpoint. Accepts a JSON body with keys such as 'term' and 'modality'.

    For demonstration purposes this endpoint performs a simple search on feature
    names and sample names containing the provided term. In a production
    implementation you would want to implement a more robust search using
    full‑text indices or a search engine.
    """
    term: Optional[str] = query.get("term")
    modality: Optional[str] = query.get("modality")
    if not term:
        return {"samples": [], "features": []}
    term_like = f"%{term.lower()}%"
    # Search samples
    stmt_samples = select(models.Sample).where(models.Sample.name.ilike(term_like))
    if modality:
        stmt_samples = stmt_samples.join(models.Dataset).where(models.Dataset.modality == modality)
    res_samples = await session.execute(stmt_samples.limit(20))
    samples = res_samples.scalars().all()
    # Search features
    stmt_features = select(models.Feature).where(models.Feature.name.ilike(term_like))
    if modality:
        stmt_features = stmt_features.join(models.Dataset).where(models.Dataset.modality == modality)
    res_features = await session.execute(stmt_features.limit(20))
    features = res_features.scalars().all()
    return {
        "samples": [schemas.Sample.model_validate(s) for s in samples],
        "features": [schemas.Feature.model_validate(f) for f in features],
    }


@app.get("/health", tags=["health"])
async def health() -> Dict[str, Any]:
    """Simple health check."""
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}
