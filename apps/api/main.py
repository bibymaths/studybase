"""
FastAPI application entry point.

This module wires up the API endpoints and dependency injection.
Endpoints implement cursor-based pagination and simple filtering to
expose the relational data stored in PostgreSQL.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import re
import secrets
import tempfile
import zipfile
from collections import deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from sqlalchemy import String, and_, asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import audit
import db_migrate
import manifest_schema
import models
import schemas
import search_fts
from database import get_session


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Bring the database schema up to date before serving requests."""
    from config import get_settings

    settings = get_settings()
    if settings.auto_migrate:
        await asyncio.to_thread(db_migrate.upgrade_head, settings.database_url)
    yield


app = FastAPI(title="Bioinformatics Platform API", version="0.1.0", lifespan=lifespan)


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


@app.get("/studies", response_model=dict[str, Any])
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


@app.get("/datasets", response_model=dict[str, Any])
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


@app.get("/datasets/{dataset_id}", response_model=dict[str, Any])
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


@app.get("/datasets/{dataset_id}/versions", response_model=dict[str, Any])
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


@app.post("/datasets/{dataset_id}/new-version", response_model=dict[str, Any])
async def create_dataset_version(
    dataset_id: int,
    user: str = Depends(require_admin_key),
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
            user_id=user,
            old_data=old_state,
            new_data=audit.snapshot(current),
        )
        await audit.record(
            session,
            table_name="datasets",
            record_id=new_dataset.id,
            operation="INSERT",
            user_id=user,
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


@app.get("/samples", response_model=dict[str, Any])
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


@app.get("/features", response_model=dict[str, Any])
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


@app.get("/measurements", response_model=dict[str, Any])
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


@app.get("/datasets/{dataset_id}/matrix", response_model=schemas.MatrixResponse)
async def get_dataset_matrix(
    dataset_id: int,
    limit: int = Query(50, gt=0, le=500, description="Max number of features to return per page"),
    offset: int = Query(0, ge=0, description="Number of features to skip (cursor position)"),
    feature_ids: list[int] | None = Query(None, description="Restrict to specific feature IDs"),
    measurement_type: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Return a paginated sparse-matrix slice for a dataset.

    The response payload is structured as three axis-label arrays
    (``timepoints``, ``features``, ``samples``) plus a single flat 1-D
    ``measurements`` array in **feature-major** order
    (``measurements[i * n_samples + j]`` is the value for
    ``features[i]`` × ``samples[j]``, or ``null`` when absent).

    Pagination is offset-based over the *feature* axis.  Use the
    ``pagination.next_offset`` field to fetch the next page; it is
    ``null`` when the last page has been reached.

    When ``measurement_type`` is provided, only features that have at
    least one measurement of that type are counted and returned.
    """
    from sqlalchemy import func as sa_func

    # ------------------------------------------------------------------ #
    # 1. Samples (all samples for the dataset – no pagination here)
    # ------------------------------------------------------------------ #
    sample_stmt = (
        select(models.Sample)
        .where(models.Sample.dataset_id == dataset_id)
        .order_by(models.Sample.id)
    )
    sample_result = await session.execute(sample_stmt)
    samples = sample_result.scalars().all()

    # ------------------------------------------------------------------ #
    # 2. Timepoints for the dataset
    # ------------------------------------------------------------------ #
    tp_stmt = (
        select(models.Timepoint)
        .where(models.Timepoint.dataset_id == dataset_id)
        .order_by(models.Timepoint.id)
    )
    tp_result = await session.execute(tp_stmt)
    timepoints = tp_result.scalars().all()

    # ------------------------------------------------------------------ #
    # 3. Total feature count (for pagination metadata).
    #    When measurement_type is given, count only features that have
    #    at least one matching measurement so pagination reflects the
    #    filtered set, not the full feature catalogue.
    # ------------------------------------------------------------------ #
    if measurement_type:
        count_stmt = (
            select(sa_func.count(sa_func.distinct(models.Measurement.feature_id)))
            .join(models.Feature, models.Measurement.feature_id == models.Feature.id)
            .where(
                models.Feature.dataset_id == dataset_id,
                models.Measurement.measurement_type == measurement_type,
                models.Measurement.is_deleted.is_(False),
            )
        )
        if feature_ids:
            count_stmt = count_stmt.where(models.Feature.id.in_(feature_ids))
    else:
        count_stmt = select(sa_func.count(models.Feature.id)).where(
            models.Feature.dataset_id == dataset_id
        )
        if feature_ids:
            count_stmt = count_stmt.where(models.Feature.id.in_(feature_ids))
    count_result = await session.execute(count_stmt)
    total_features: int = count_result.scalar_one()

    # ------------------------------------------------------------------ #
    # 4. Paginated feature slice.
    #    When measurement_type is given, restrict to features that have
    #    at least one measurement of that type.
    # ------------------------------------------------------------------ #
    if measurement_type:
        feat_stmt = (
            select(models.Feature)
            .join(models.Measurement, models.Measurement.feature_id == models.Feature.id)
            .where(
                models.Feature.dataset_id == dataset_id,
                models.Measurement.measurement_type == measurement_type,
                models.Measurement.is_deleted.is_(False),
            )
            .distinct()
            .order_by(models.Feature.id)
            .offset(offset)
            .limit(limit)
        )
    else:
        feat_stmt = (
            select(models.Feature)
            .where(models.Feature.dataset_id == dataset_id)
            .order_by(models.Feature.id)
            .offset(offset)
            .limit(limit)
        )
    if feature_ids:
        feat_stmt = feat_stmt.where(models.Feature.id.in_(feature_ids))
    feat_result = await session.execute(feat_stmt)
    features = feat_result.scalars().all()

    # ------------------------------------------------------------------ #
    # 5. Build empty response when there are no samples or features
    # ------------------------------------------------------------------ #
    next_offset: int | None = None
    if offset + limit < total_features:
        next_offset = offset + limit

    if not samples or not features:
        return schemas.MatrixResponse(
            dataset_id=dataset_id,
            timepoints=[schemas.MatrixTimepoint.model_validate(tp) for tp in timepoints],
            features=[schemas.MatrixFeature.model_validate(f) for f in features],
            samples=[schemas.MatrixSample.model_validate(s) for s in samples],
            measurements=[],
            pagination=schemas.MatrixPagination(
                limit=limit,
                offset=offset,
                total_features=total_features,
                next_offset=next_offset,
            ),
        )

    # ------------------------------------------------------------------ #
    # 6. Measurements for the current feature slice
    # ------------------------------------------------------------------ #
    feature_id_page = [f.id for f in features]
    sample_ids = [s.id for s in samples]

    meas_stmt = (
        select(
            models.Measurement.feature_id,
            models.Measurement.sample_id,
            models.Measurement.value,
        )
        .where(
            models.Measurement.feature_id.in_(feature_id_page),
            models.Measurement.sample_id.in_(sample_ids),
            models.Measurement.is_deleted.is_(False),
        )
        .order_by(models.Measurement.feature_id, models.Measurement.sample_id)
    )
    if measurement_type:
        meas_stmt = meas_stmt.where(models.Measurement.measurement_type == measurement_type)

    meas_result = await session.execute(meas_stmt)
    # Build lookup: (feature_id, sample_id) -> value
    lookup: dict[tuple, float] = {(row.feature_id, row.sample_id): row.value for row in meas_result}

    # ------------------------------------------------------------------ #
    # 7. Flatten to 1-D measurement array (feature-major order)
    # ------------------------------------------------------------------ #
    flat_measurements: list[float | None] = [
        lookup.get((fid, sid)) for fid in feature_id_page for sid in sample_ids
    ]

    return schemas.MatrixResponse(
        dataset_id=dataset_id,
        timepoints=[schemas.MatrixTimepoint.model_validate(tp) for tp in timepoints],
        features=[schemas.MatrixFeature.model_validate(f) for f in features],
        samples=[schemas.MatrixSample.model_validate(s) for s in samples],
        measurements=flat_measurements,
        pagination=schemas.MatrixPagination(
            limit=limit,
            offset=offset,
            total_features=total_features,
            next_offset=next_offset,
        ),
    )


@app.get("/datasets/{dataset_id}/export")
async def export_dataset(
    dataset_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Export a dataset as a ZIP archive containing a study manifest and matrix CSV.

    The archive contains two files:

    * ``study_manifest.json`` – a fully populated manifest in the strict schema
      format expected by the ingestion pipeline, including ontology terms,
      repository accessions, and publication metadata drawn from the parent
      study record.
    * ``<dataset_name>_matrix.csv`` – the complete feature × sample expression
      matrix for the dataset, in the ``index_col=0`` CSV format that
      ``ingest_study.py`` requires (features as rows, samples as columns,
      empty top-left cell).

    Returns 404 when the dataset is not found, deleted, or already archived.
    Returns 422 when the study record is missing metadata required by the
    ingestion schema (e.g. ``ncbi_taxon_id``, accessions for rna_seq/ptm).
    """
    # ------------------------------------------------------------------
    # 1. Fetch dataset and its parent study.
    #    Only non-archived datasets are exportable; archived versions are
    #    historical snapshots and should not be re-ingested.
    # ------------------------------------------------------------------
    stmt = (
        select(models.Dataset)
        .options(selectinload(models.Dataset.study))
        .where(
            models.Dataset.id == dataset_id,
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
        )
    )
    result = await session.execute(stmt)
    dataset = result.scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found or already archived")

    study = dataset.study
    if study is None or study.is_deleted:
        raise HTTPException(status_code=404, detail="Parent study not found")

    # ------------------------------------------------------------------
    # 2. Fetch features and samples (ordered for stable output)
    # ------------------------------------------------------------------
    feat_result = await session.execute(
        select(models.Feature)
        .where(models.Feature.dataset_id == dataset_id)
        .order_by(models.Feature.id)
    )
    features = feat_result.scalars().all()

    sample_result = await session.execute(
        select(models.Sample)
        .where(models.Sample.dataset_id == dataset_id)
        .order_by(models.Sample.id)
    )
    samples = sample_result.scalars().all()

    # ------------------------------------------------------------------
    # 3. Fetch non-deleted measurements and build (feature_id, sample_id)
    #    lookup table for O(1) access during CSV construction
    # ------------------------------------------------------------------
    lookup: dict[tuple, float] = {}
    if features and samples:
        feature_ids = [f.id for f in features]
        sample_ids = [s.id for s in samples]
        meas_result = await session.execute(
            select(
                models.Measurement.feature_id,
                models.Measurement.sample_id,
                models.Measurement.value,
            ).where(
                models.Measurement.feature_id.in_(feature_ids),
                models.Measurement.sample_id.in_(sample_ids),
                models.Measurement.is_deleted.is_(False),
            )
        )
        lookup = {(row.feature_id, row.sample_id): row.value for row in meas_result}

    # ------------------------------------------------------------------
    # 4. Build matrix CSV in memory (pandas index_col=0 compatible)
    #    Format:  "",sample1,sample2,...
    #             feature_A,1.0,2.0,...
    # ------------------------------------------------------------------
    # Sanitise the dataset name to produce a safe filename component.
    safe_name = re.sub(r"[^\w\-]", "_", dataset.name)
    csv_filename = f"{safe_name}_matrix.csv"

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    # Header row: empty top-left cell, then one column per sample
    writer.writerow([""] + [s.name for s in samples])
    # Data rows: feature name followed by measurement values (empty string for NaN)
    for feat in features:
        row: list[Any] = [feat.name]
        for samp in samples:
            val = lookup.get((feat.id, samp.id))
            row.append("" if val is None else val)
        writer.writerow(row)

    # ------------------------------------------------------------------
    # 5. Reconstruct study_manifest.json from DB JSONB fields
    # ------------------------------------------------------------------
    ontology_data: dict[str, Any] = study.ontology or {}
    # Build ontology block, omitting None values for optional fields
    ontology_block: dict[str, Any] = {
        "ncbi_taxon_id": ontology_data.get("ncbi_taxon_id"),
    }
    for opt_key in ("tissue_bto", "disease_mondo", "mod_unimod"):
        val = ontology_data.get(opt_key)
        if val is not None:
            ontology_block[opt_key] = val

    # Dataset entry within the manifest
    dataset_entry: dict[str, Any] = {
        "name": dataset.name,
        "modality": dataset.modality,
        "matrix_file": csv_filename,
    }
    if dataset.description:
        dataset_entry["description"] = dataset.description
    if dataset.time_unit:
        dataset_entry["time_unit"] = dataset.time_unit

    manifest_dict: dict[str, Any] = {
        "study_name": study.name,
        "file_resources": [
            {
                "filename": csv_filename,
                "file_type": "text/csv",
                "description": f"Expression matrix for dataset '{dataset.name}'",
            }
        ],
        "datasets": [dataset_entry],
        "ontology": ontology_block,
    }
    if study.description is not None:
        manifest_dict["description"] = study.description

    publication_data: dict[str, Any] = study.publication or {}
    publication_block = {k: v for k, v in publication_data.items() if v is not None}
    if publication_block:
        manifest_dict["publication"] = publication_block

    accessions_data: dict[str, Any] = study.accessions or {}
    accessions_block = {k: v for k, v in accessions_data.items() if v is not None}
    if accessions_block:
        manifest_dict["accessions"] = accessions_block

    # Validate the reconstructed manifest against the strict ingestion schema.
    # This ensures the exported archive can be re-ingested without modification.
    # A 422 is returned when the study record is missing required metadata.
    try:
        manifest_schema.StudyManifest.model_validate(manifest_dict)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Study record is missing metadata required for export: {exc.errors()}",
        )

    # ------------------------------------------------------------------
    # 6. Package both files into a ZIP archive.
    #    Use SpooledTemporaryFile so the buffer spills to disk when the
    #    archive exceeds 10 MB, avoiding OOM for large datasets.
    # ------------------------------------------------------------------
    spooled: Any = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
    with zipfile.ZipFile(spooled, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("study_manifest.json", json.dumps(manifest_dict, indent=2))
        zf.writestr(csv_filename, csv_buf.getvalue())
    spooled.seek(0)

    def _iter_chunks(buf: Any, chunk_size: int = 65536):
        """Yield fixed-size binary chunks from a file-like object."""
        while True:
            chunk = buf.read(chunk_size)
            if not chunk:
                break
            yield chunk

    zip_filename = f"dataset_{dataset_id}_export.zip"
    return StreamingResponse(
        _iter_chunks(spooled),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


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


def _as_json_number(value: str) -> int | float | None:
    """Return ``value`` as the JSON number it spells, or None ("9606" -> 9606)."""
    try:
        parsed = json.loads(value)
    except ValueError:
        return None
    if isinstance(parsed, bool) or not isinstance(parsed, (int, float)):
        return None
    return parsed


# Regex for valid JSONB ontology filter keys (alphanumeric + underscore, must
# start with a letter or underscore).  Validated to prevent JSON path injection
# on SQLite where paths are interpolated into strings.
_ONTOLOGY_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# Max prefix length used when deduplicating dataset-level feature matches
# by (dataset_id, feature_name).
_FEATURE_NAME_KEY_LENGTH = 50


@app.get("/search", response_model=dict[str, Any])
async def search_studies(
    request: Request,
    q: str | None = Query(
        None,
        description=(
            "Full-text search query applied to study name, description, and dataset-level content"
        ),
    ),
    limit: int = Query(50, gt=0, le=100),
    cursor: int | None = Query(None),
    fields: str | None = Query(
        None,
        description=(
            "Comma-separated list of fields to search. "
            "Supported values: study, dataset, modality, description, samples, features. "
            "Omit or pass all values to search everywhere (default behavior)."
        ),
    ),
    session: AsyncSession = Depends(get_session),
):
    """Global search across studies and dataset-level content.

    **Full-text search** (``q``) matches against:
    - study name and description, as whole words after stemming (tsvector on
      PostgreSQL, FTS5 on SQLite)
    - study ontology term values
    - dataset name, description, and modality
    - feature names within datasets
    - sample names within datasets

    **Field scoping** (``fields``) restricts the search to a subset of fields:
    - ``study`` — study name
    - ``description`` — study and dataset descriptions
    - ``dataset`` — dataset names
    - ``modality`` — dataset modality labels
    - ``features`` — feature (gene/protein) names
    - ``samples`` — sample names

    When ``fields`` is omitted, all fields are searched (default behavior).

    **Ontology filters** — any extra query parameter that is *not* one of
    ``q``, ``limit``, ``cursor``, or ``fields`` is treated as an exact-match
    filter on a key inside the ``studies.ontology`` JSONB column::

        GET /search?q=diabetes&ncbi_taxon_id=9606&modality=time_series

    Multiple ontology filters are combined with AND semantics.

    **Order and pagination.** With a text query (``q``) and study-level fields,
    studies are ordered by relevance (PostgreSQL ``ts_rank``, SQLite FTS5 BM25;
    each study carries its ``relevance``, comparable within one backend only),
    and ``next_cursor`` is an offset into that order.  Without a text query they
    are ordered by id and ``next_cursor`` is the last id.  ``order`` in the
    response says which ("relevance" or "id"); pass ``next_cursor`` back as is.

    Returns paginated :class:`schemas.StudySummary` objects plus enriched
    result summaries: ``dataset_matches``, ``measurement_info``,
    ``matrix_info``, ``modality_distribution``, and ``tissue_distribution``.
    """
    _all_search_fields = {"study", "dataset", "modality", "description", "samples", "features"}
    reserved = {"q", "limit", "cursor", "fields"}

    # Parse enabled fields; default to all when not specified.
    # Frontend may send fields=_none to indicate "search nothing" (all checkboxes unchecked).
    if fields:
        if fields.strip() == "_none":
            enabled_fields: set = set()
        else:
            enabled_fields = {
                f.strip() for f in fields.split(",") if f.strip() in _all_search_fields
            }
            if not enabled_fields:
                enabled_fields = _all_search_fields
    else:
        enabled_fields = _all_search_fields

    ontology_filters: dict[str, str] = {
        k: v for k, v in request.query_params.items() if k not in reserved
    }

    # Validate ontology filter keys to prevent path injection.
    for key in ontology_filters:
        if not _ONTOLOGY_KEY_RE.match(key):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid ontology filter key: {key!r}. Keys must match [A-Za-z_][A-Za-z0-9_]*."
                ),
            )

    is_postgres = session.get_bind().dialect.name == "postgresql"

    # ── Study-level search ────────────────────────────────────────────────────
    study_stmt = select(models.Study).where(models.Study.is_deleted.is_(False))

    search_study_level = "study" in enabled_fields or "description" in enabled_fields
    # With a text query, studies are ordered by relevance (ts_rank / BM25) and
    # the cursor is an offset into that order; without one, by id with an id cursor.
    score_expr = None
    if q and search_study_level:
        if is_postgres:
            # On PostgreSQL, honor field scoping:
            # - if both study and description are enabled, use the combined search_vector;
            # - otherwise, build field-specific to_tsvector conditions.
            tsquery = func.plainto_tsquery("english", q)
            if "study" in enabled_fields and "description" in enabled_fields:
                study_stmt = study_stmt.where(models.Study.search_vector.op("@@")(tsquery))
                score_expr = func.ts_rank(models.Study.search_vector, tsquery)
            else:
                study_conditions = []
                scores = []
                for field, column in (
                    ("study", models.Study.name),
                    ("description", models.Study.description),
                ):
                    if field in enabled_fields:
                        vector = func.to_tsvector("english", func.coalesce(column, ""))
                        study_conditions.append(vector.op("@@")(tsquery))
                        scores.append(func.ts_rank(vector, tsquery))
                if study_conditions:
                    study_stmt = study_stmt.where(or_(*study_conditions))
                    score_expr = scores[0] if len(scores) == 1 else scores[0] + scores[1]
        else:
            # SQLite: the FTS5 table studies_fts gives the same word-and-stem
            # matching as the tsvector search above (see search_fts.py).
            fts_columns = [
                column
                for field, column in (("study", "name"), ("description", "description"))
                if field in enabled_fields
            ]
            expression = search_fts.match_expression(q, fts_columns)
            if expression is None:
                study_stmt = study_stmt.where(models.Study.id.is_(None))
            else:
                fts = search_fts.ranked_matches(expression)
                study_stmt = study_stmt.join(fts, fts.c.fts_id == models.Study.id)
                score_expr = fts.c.fts_score
    elif q and not search_study_level:
        # No study-level text search enabled; return an empty paginated set from study query.
        study_stmt = study_stmt.where(models.Study.id.is_(None))

    for key, value in ontology_filters.items():
        if is_postgres:
            # A query value is always a string, but the stored value may be a
            # number (ncbi_taxon_id: 9606).  Match either, as SQLite's text
            # comparison does; containment (@>) keeps the GIN index usable.
            candidates: list[Any] = [value]
            number = _as_json_number(value)
            if number is not None:
                candidates.append(number)
            study_stmt = study_stmt.where(
                or_(
                    *(
                        models.Study.ontology.op("@>")(
                            func.cast({key: c}, models.Study.ontology.type)
                        )
                        for c in candidates
                    )
                )
            )
        else:
            study_stmt = study_stmt.where(
                func.cast(
                    func.json_extract(models.Study.ontology, f"$.{key}"),
                    String,
                )
                == value
            )

    # Pagination: by relevance with an offset cursor, or by id with an id cursor.
    next_cursor = None
    relevance: dict[int, float] = {}
    if score_expr is not None:
        offset = max(cursor or 0, 0)
        study_stmt = (
            study_stmt.add_columns(score_expr.label("relevance"))
            .order_by(desc("relevance"), asc(models.Study.id))
            .offset(offset)
            .limit(limit + 1)
        )
        rows = (await session.execute(study_stmt)).all()
        if len(rows) > limit:
            next_cursor = offset + limit
            rows = rows[:limit]
        study_items = [row[0] for row in rows]
        relevance = {row[0].id: float(row[1]) for row in rows}
    else:
        if cursor is not None:
            study_stmt = study_stmt.where(models.Study.id > cursor)
        study_stmt = study_stmt.order_by(asc(models.Study.id)).limit(limit + 1)
        study_items = (await session.execute(study_stmt)).scalars().all()
        if len(study_items) > limit:
            next_cursor = study_items[limit - 1].id
            study_items = study_items[:limit]

    study_ids_from_studies = {s.id for s in study_items}

    # ── Dataset-level pattern search (across all studies) ────────────────────
    # When a query is present, search datasets and features for pattern matches
    # so the result set covers dataset-level content across all studies.
    # Field scoping is applied: only search the fields in `enabled_fields`.
    dataset_matches: list[dict[str, Any]] = []
    extra_study_ids: set = set()

    if q:
        like_q = f"%{q.lower()}%"

        # Search datasets: name, description, modality (scoped by enabled_fields)
        ds_conditions = []
        if "dataset" in enabled_fields:
            ds_conditions.append(models.Dataset.name.ilike(like_q))
        if "description" in enabled_fields:
            ds_conditions.append(models.Dataset.description.ilike(like_q))
        if "modality" in enabled_fields:
            ds_conditions.append(models.Dataset.modality.ilike(like_q))

        if ds_conditions:
            ds_stmt = (
                select(models.Dataset)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    or_(*ds_conditions),
                )
                .order_by(asc(models.Dataset.id))
                .limit(200)
            )
            ds_result = await session.execute(ds_stmt)
            matched_datasets = ds_result.scalars().all()

            for ds in matched_datasets:
                matched_fields = []
                if "dataset" in enabled_fields and ds.name and q.lower() in ds.name.lower():
                    matched_fields.append({"field": "dataset_name", "snippet": ds.name})
                if (
                    "description" in enabled_fields
                    and ds.description
                    and q.lower() in ds.description.lower()
                ):
                    matched_fields.append(
                        {"field": "dataset_description", "snippet": ds.description[:200]}
                    )
                if (
                    "modality" in enabled_fields
                    and ds.modality
                    and q.lower() in ds.modality.lower()
                ):
                    matched_fields.append({"field": "modality", "snippet": ds.modality})
                if matched_fields:
                    dataset_matches.append(
                        {
                            "dataset_id": ds.id,
                            "dataset_name": ds.name,
                            "study_id": ds.study_id,
                            "modality": ds.modality,
                            "match_type": "dataset",
                            "matched_fields": matched_fields,
                        }
                    )
                    if ds.study_id is not None:
                        extra_study_ids.add(ds.study_id)

        # Search features: name across all datasets (when features field is enabled)
        if "features" in enabled_fields:
            feat_stmt = (
                select(
                    models.Feature,
                    models.Dataset.study_id,
                    models.Dataset.name.label("dataset_name"),
                    models.Dataset.modality,
                )
                .join(models.Dataset, models.Feature.dataset_id == models.Dataset.id)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    models.Feature.name.ilike(like_q),
                )
                .order_by(asc(models.Feature.id))
                .limit(200)
            )
            feat_result = await session.execute(feat_stmt)
            feat_rows = feat_result.all()

            # Deduplicate by dataset_id; aggregate up to FEATURE_MATCH_MAX matched
            # feature names per dataset.
            _FEATURE_MATCH_MAX = 5
            seen_feat_datasets: dict[int, dict[str, Any]] = {}
            for row in feat_rows:
                feat = row[0]
                study_id = row[1]
                ds_name = row[2]
                modality = row[3]
                existing_match = seen_feat_datasets.get(feat.dataset_id)
                if existing_match is None:
                    match_entry: dict[str, Any] = {
                        "dataset_id": feat.dataset_id,
                        "dataset_name": ds_name,
                        "study_id": study_id,
                        "modality": modality,
                        "match_type": "feature",
                        "matched_fields": [{"field": "feature_name", "snippet": feat.name}],
                    }
                    dataset_matches.append(match_entry)
                    seen_feat_datasets[feat.dataset_id] = match_entry
                    if study_id is not None:
                        extra_study_ids.add(study_id)
                else:
                    matched_fields_list = existing_match.get("matched_fields") or []
                    if len(matched_fields_list) < _FEATURE_MATCH_MAX:
                        matched_fields_list.append({"field": "feature_name", "snippet": feat.name})
                        existing_match["matched_fields"] = matched_fields_list

        # Search samples: name across all datasets (when samples field is enabled)
        if "samples" in enabled_fields:
            sample_stmt = (
                select(
                    models.Sample,
                    models.Dataset.study_id,
                    models.Dataset.name.label("dataset_name"),
                    models.Dataset.modality,
                )
                .join(models.Dataset, models.Sample.dataset_id == models.Dataset.id)
                .join(models.Study, models.Dataset.study_id == models.Study.id)
                .where(
                    models.Dataset.is_deleted.is_(False),
                    models.Dataset.is_archived.is_(False),
                    models.Study.is_deleted.is_(False),
                    models.Sample.name.ilike(like_q),
                )
                .order_by(asc(models.Sample.id))
                .limit(200)
            )
            sample_result = await session.execute(sample_stmt)
            sample_rows = sample_result.all()

            # Deduplicate by dataset to avoid flooding the matches list
            seen_sample_datasets: set = set()
            for row in sample_rows:
                sample = row[0]
                study_id = row[1]
                ds_name = row[2]
                modality = row[3]
                if sample.dataset_id not in seen_sample_datasets:
                    seen_sample_datasets.add(sample.dataset_id)
                    dataset_matches.append(
                        {
                            "dataset_id": sample.dataset_id,
                            "dataset_name": ds_name,
                            "study_id": study_id,
                            "modality": modality,
                            "match_type": "sample",
                            "matched_fields": [{"field": "sample_name", "snippet": sample.name}],
                        }
                    )
                    if study_id is not None:
                        extra_study_ids.add(study_id)

    # ── Collect all matched study IDs ────────────────────────────────────────
    all_matched_study_ids = study_ids_from_studies | extra_study_ids

    # Fetch any extra studies found via dataset/feature matches (not already in paginated list)
    extra_studies: list[models.Study] = []
    extra_ids_to_fetch = extra_study_ids - study_ids_from_studies
    if extra_ids_to_fetch:
        extra_stmt = select(models.Study).where(
            models.Study.is_deleted.is_(False),
            models.Study.id.in_(extra_ids_to_fetch),
        )
        extra_result = await session.execute(extra_stmt)
        extra_studies = list(extra_result.scalars().all())

    all_studies = list(study_items) + extra_studies

    # ── Aggregate summaries from matched studies ──────────────────────────────
    # Fetch all non-archived datasets belonging to matched studies for aggregation.
    agg_datasets: list[models.Dataset] = []
    if all_matched_study_ids:
        agg_ds_stmt = select(models.Dataset).where(
            models.Dataset.study_id.in_(all_matched_study_ids),
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
        )
        agg_ds_result = await session.execute(agg_ds_stmt)
        agg_datasets = list(agg_ds_result.scalars().all())

    # Modality distribution — from actual datasets
    modality_counts: dict[str, int] = {}
    for ds in agg_datasets:
        if ds.modality:
            modality_counts[ds.modality] = modality_counts.get(ds.modality, 0) + 1

    modality_distribution = [
        {"modality": k, "count": v} for k, v in sorted(modality_counts.items(), key=lambda x: -x[1])
    ]

    # Tissue distribution — from study ontology
    tissue_counts: dict[str, int] = {}
    for study in all_studies:
        ont = study.ontology or {}
        tissue = ont.get("tissue")
        if tissue:
            t = str(tissue)
            tissue_counts[t] = tissue_counts.get(t, 0) + 1

    tissue_distribution = [
        {"tissue": k, "count": v} for k, v in sorted(tissue_counts.items(), key=lambda x: -x[1])
    ]

    # Measurement info — distinct measurement types across matched datasets
    measurement_info: dict[str, Any] = {
        "total_datasets": len(agg_datasets),
        "modality_counts": modality_counts,
    }
    if agg_datasets:
        ds_ids = [ds.id for ds in agg_datasets]
        mtype_stmt = (
            select(
                models.Measurement.measurement_type, func.count(models.Measurement.id).label("cnt")
            )
            .where(
                models.Measurement.feature_id.in_(
                    select(models.Feature.id).where(models.Feature.dataset_id.in_(ds_ids))
                ),
                models.Measurement.is_deleted.is_(False),
            )
            .group_by(models.Measurement.measurement_type)
            .order_by(asc(models.Measurement.measurement_type))
        )
        mtype_result = await session.execute(mtype_stmt)
        measurement_types = [
            {"measurement_type": row[0] or "unspecified", "count": row[1]}
            for row in mtype_result.all()
        ]
        measurement_info["measurement_types"] = measurement_types
    else:
        measurement_info["measurement_types"] = []

    # Matrix info — dataset-level summary
    # datasets_with_accessions: count datasets whose parent study has accession data.
    study_ids_with_accessions = {
        s.id for s in all_studies if s.accessions and len(s.accessions) > 0
    }
    datasets_with_accessions_count = sum(
        1 for ds in agg_datasets if getattr(ds, "study_id", None) in study_ids_with_accessions
    )
    matrix_info = {
        "total_datasets": len(agg_datasets),
        "datasets_with_accessions": datasets_with_accessions_count,
        "accession_sources": sorted(
            {src for s in all_studies if s.accessions for src in s.accessions.keys()}
        ),
        "modalities_present": sorted(modality_counts.keys()),
    }

    return {
        "query": q or "",
        "order": "relevance" if score_expr is not None else "id",
        "data": [
            schemas.StudySummary.model_validate(item).model_copy(
                update={"relevance": relevance.get(item.id)}
            )
            for item in study_items
        ],
        "next_cursor": next_cursor,
        "match_summary": {
            # total_studies reflects the paginated study_items set (what is returned in data).
            # Additional studies found via dataset/feature/sample matches are surfaced via
            # dataset_matches provenance and included in aggregations, but not in data.
            "total_studies": len(study_items),
            "total_dataset_matches": len(dataset_matches),
            "total_datasets": len(agg_datasets),
        },
        "dataset_matches": dataset_matches[:100],
        "measurement_info": measurement_info,
        "matrix_info": matrix_info,
        "modality_distribution": modality_distribution,
        "tissue_distribution": tissue_distribution,
    }


@app.get("/search/autocomplete", response_model=dict[str, Any])
async def search_autocomplete(
    q: str = Query(..., min_length=1, description="Partial term to auto-complete"),
    limit: int = Query(10, gt=0, le=50),
    session: AsyncSession = Depends(get_session),
):
    """Auto-complete suggestions for the Discovery Engine search bar.

    Returns up to ``limit`` matching biological feature names (genes/proteins)
    and distinct ontology term values (disease, organism common names extracted
    from the ``studies.ontology`` JSONB column) whose text starts with or
    contains the supplied partial query ``q``.

    Results are divided into two lists:

    * ``features`` – distinct feature names from the ``features`` table that
      match ``q`` case-insensitively.
    * ``ontology_terms`` – ``{key, value}`` pairs extracted from the
      ``studies.ontology`` column for the keys ``disease`` and
      ``organism_name``.  Only non-null string-valued entries that match ``q``
      are returned.
    """
    like_q = f"%{q.lower()}%"

    # ------------------------------------------------------------------
    # 1. Feature name suggestions
    # ------------------------------------------------------------------
    feat_stmt = (
        select(models.Feature.name)
        .join(models.Dataset, models.Feature.dataset_id == models.Dataset.id)
        .join(models.Study, models.Dataset.study_id == models.Study.id)
        .where(
            models.Feature.name.ilike(like_q),
            models.Study.is_deleted.is_(False),
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
        )
        .distinct()
        .order_by(models.Feature.name)
        .limit(limit)
    )
    feat_result = await session.execute(feat_stmt)
    feature_names: list[str] = [row[0] for row in feat_result.all()]

    # ------------------------------------------------------------------
    # 2. Ontology term suggestions (disease + organism_name)
    # ------------------------------------------------------------------
    is_postgres = session.get_bind().dialect.name == "postgresql"
    ontology_terms: list[dict[str, str]] = []

    for ont_key in ("disease", "organism_name"):
        if is_postgres:
            # Extract the text value for each key from the JSONB column.
            value_expr = models.Study.ontology[ont_key].astext
        else:
            value_expr = func.json_extract(models.Study.ontology, f"$.{ont_key}")

        ont_stmt = (
            select(value_expr)
            .where(
                models.Study.is_deleted.is_(False),
                models.Study.ontology.isnot(None),
                value_expr.isnot(None),
                func.lower(func.cast(value_expr, String)).contains(q.lower()),
            )
            .distinct()
            .order_by(value_expr)
            .limit(limit)
        )
        ont_result = await session.execute(ont_stmt)
        for row in ont_result.all():
            val = row[0]
            if val is not None:
                ontology_terms.append({"key": ont_key, "value": str(val)})

    return {"features": feature_names, "ontology_terms": ontology_terms}


@app.post("/search", response_model=dict[str, Any])
async def search(
    query: dict[str, Any],
    session: AsyncSession = Depends(get_session),
):
    """Generic search endpoint. Accepts a JSON body with keys such as 'term' and 'modality'.

    For demonstration purposes this endpoint performs a simple search on feature
    names and sample names containing the provided term. In a production
    implementation you would want to implement a more robust search using
    full-text indices or a search engine.
    """
    term: str | None = query.get("term")
    modality: str | None = query.get("modality")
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
        stmt_features = stmt_features.join(models.Dataset).where(
            models.Dataset.modality == modality
        )
    res_features = await session.execute(stmt_features.limit(20))
    features = res_features.scalars().all()
    return {
        "samples": [schemas.Sample.model_validate(s) for s in samples],
        "features": [schemas.Feature.model_validate(f) for f in features],
    }


@app.get("/health", tags=["health"])
async def health() -> dict[str, Any]:
    """Simple health check."""
    return {"status": "ok", "timestamp": datetime.now(UTC).replace(tzinfo=None).isoformat()}


# ---------------------------------------------------------------------------
# Soft-delete endpoints
# ---------------------------------------------------------------------------


@app.delete("/studies/{study_id}", response_model=dict[str, Any])
async def delete_study(
    study_id: int,
    user: str = Depends(require_admin_key),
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
        user_id=user,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": study_id}


@app.delete("/datasets/{dataset_id}", response_model=dict[str, Any])
async def delete_dataset(
    dataset_id: int,
    user: str = Depends(require_admin_key),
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
        user_id=user,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": dataset_id}


@app.delete("/measurements/{measurement_id}", response_model=dict[str, Any])
async def delete_measurement(
    measurement_id: int,
    user: str = Depends(require_admin_key),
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
        user_id=user,
        old_data=old_state,
    )
    await session.commit()
    return {"deleted": True, "id": measurement_id}


# ---------------------------------------------------------------------------
# Global Gene/Feature Search – trajectory endpoint
# ---------------------------------------------------------------------------


@app.get("/features/trajectory", response_model=schemas.FeatureTrajectoryResponse)
async def get_feature_trajectory(
    feature_name: str = Query(..., description="Feature name to search for (e.g. TP53)."),
    measurement_type: str | None = Query(
        None,
        description="Restrict to a specific measurement type (e.g. rna_tpm, rna_count).",
    ),
    session: AsyncSession = Depends(get_session),
):
    """Global Gene/Feature Search.

    Returns the expression trajectory of the requested feature across **all**
    public (non-deleted, non-archived) datasets, grouped by study.

    For each matching feature the response includes:

    * Timepoints ordered chronologically (by ``time_value`` then ``id``).
    * Per-timepoint mean expression value averaged across all associated samples.
    * Values normalised relative to the **control timepoint** — defined as the
      first (earliest) timepoint in each dataset.  ``normalized_value`` is
      ``mean_value / control_mean``; it is ``None`` when the control mean is
      zero or missing.
    """
    # ------------------------------------------------------------------
    # Step 1 – find features whose name matches (case-insensitive) in
    #          active datasets belonging to active studies.
    # ------------------------------------------------------------------
    stmt = (
        select(models.Feature, models.Dataset, models.Study)
        .join(models.Dataset, models.Feature.dataset_id == models.Dataset.id)
        .join(models.Study, models.Dataset.study_id == models.Study.id)
        .where(
            func.lower(models.Feature.name) == func.lower(feature_name),
            models.Dataset.is_deleted.is_(False),
            models.Dataset.is_archived.is_(False),
            models.Study.is_deleted.is_(False),
        )
        .order_by(
            asc(models.Study.id),
            asc(models.Dataset.id),
            asc(models.Feature.id),
        )
    )
    result = await session.execute(stmt)
    rows = result.all()

    if not rows:
        return schemas.FeatureTrajectoryResponse(
            feature_name=feature_name,
            total_datasets=0,
            results=[],
        )

    feature_ids = [row[0].id for row in rows]
    dataset_ids = list({row[1].id for row in rows})

    # ------------------------------------------------------------------
    # Step 2 – fetch timepoints for the matched datasets.
    # Order by id only here; chronological sort happens in Python to
    # avoid NULLS LAST dialect differences (SQLite vs PostgreSQL).
    # ------------------------------------------------------------------
    tp_stmt = (
        select(models.Timepoint)
        .where(models.Timepoint.dataset_id.in_(dataset_ids))
        .order_by(asc(models.Timepoint.id))
    )
    tp_result = await session.execute(tp_stmt)
    all_timepoints = tp_result.scalars().all()

    # Group and sort timepoints per dataset chronologically.
    timepoints_by_dataset: dict[int, list[Any]] = {}
    for tp in all_timepoints:
        timepoints_by_dataset.setdefault(tp.dataset_id, []).append(tp)
    for ds_id in timepoints_by_dataset:
        timepoints_by_dataset[ds_id].sort(
            key=lambda tp: (
                tp.time_value is None,
                tp.time_value if tp.time_value is not None else datetime.min,
                tp.id,
            )
        )

    # ------------------------------------------------------------------
    # Step 3 – fetch samples for the matched datasets.
    # ------------------------------------------------------------------
    samples_stmt = select(models.Sample).where(models.Sample.dataset_id.in_(dataset_ids))
    samples_result = await session.execute(samples_stmt)
    all_samples = samples_result.scalars().all()

    # Index: (dataset_id, timepoint_id) -> [Sample, ...]
    samples_by_dataset_tp: dict[tuple, list[Any]] = {}
    for s in all_samples:
        key = (s.dataset_id, s.timepoint_id)
        samples_by_dataset_tp.setdefault(key, []).append(s)

    # ------------------------------------------------------------------
    # Step 4 – fetch measurements for the matched feature IDs.
    # ------------------------------------------------------------------
    m_stmt = select(models.Measurement).where(
        models.Measurement.feature_id.in_(feature_ids),
        models.Measurement.is_deleted.is_(False),
    )
    if measurement_type:
        m_stmt = m_stmt.where(models.Measurement.measurement_type == measurement_type)
    m_result = await session.execute(m_stmt)
    all_measurements = m_result.scalars().all()

    # Fast lookup: (feature_id, sample_id) -> value.
    # When measurement_type is not provided multiple measurement rows may exist
    # for the same (feature_id, sample_id) (different measurement types).
    # Silently picking the last would yield nondeterministic results, so we
    # detect that situation early and ask the caller to disambiguate.
    if not measurement_type:
        measurements_by_key: dict[tuple[int, int], list[models.Measurement]] = {}
        for m in all_measurements:
            key = (m.feature_id, m.sample_id)
            measurements_by_key.setdefault(key, []).append(m)

        duplicate_keys = [key for key, ms in measurements_by_key.items() if len(ms) > 1]
        if duplicate_keys:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Multiple measurements found for the same feature and sample "
                    "without specifying 'measurement_type'. Please provide a "
                    "'measurement_type' query parameter to disambiguate "
                    "(e.g. rna_tpm, rna_count)."
                ),
            )

        measurement_lookup: dict[tuple[int, int], float] = {
            key: ms[0].value for key, ms in measurements_by_key.items()
        }
    else:
        measurement_lookup = {(m.feature_id, m.sample_id): m.value for m in all_measurements}

    # ------------------------------------------------------------------
    # Step 5 – assemble the response, grouped by study.
    # ------------------------------------------------------------------
    # Build: study_id -> (Study, {dataset_id -> (Dataset, [Feature, ...])})
    study_index: dict[int, tuple] = {}
    for row in rows:
        feature, dataset, study = row[0], row[1], row[2]
        if study.id not in study_index:
            study_index[study.id] = (study, {})
        ds_map = study_index[study.id][1]
        if dataset.id not in ds_map:
            ds_map[dataset.id] = (dataset, [])
        ds_map[dataset.id][1].append(feature)

    results: list[schemas.StudyTrajectory] = []
    for study_id, (study, ds_map) in sorted(study_index.items()):
        study_datasets: list[schemas.DatasetTrajectory] = []

        for dataset_id, (dataset, features) in sorted(ds_map.items()):
            timepoints = timepoints_by_dataset.get(dataset_id, [])
            control_tp_id: int | None = timepoints[0].id if timepoints else None

            for feature in features:
                control_mean: float | None = None
                trajectory: list[schemas.TimepointTrajectory] = []

                for tp in timepoints:
                    samples_for_tp = samples_by_dataset_tp.get((dataset_id, tp.id), [])
                    sample_ids = [s.id for s in samples_for_tp]
                    sample_values: list[float | None] = [
                        measurement_lookup.get((feature.id, s.id)) for s in samples_for_tp
                    ]
                    valid = [v for v in sample_values if v is not None]
                    mean_val: float | None = sum(valid) / len(valid) if valid else None
                    is_ctrl = tp.id == control_tp_id
                    if is_ctrl:
                        control_mean = mean_val

                    trajectory.append(
                        schemas.TimepointTrajectory(
                            timepoint_id=tp.id,
                            timepoint_label=tp.label,
                            time_value=tp.time_value,
                            is_control=is_ctrl,
                            mean_value=mean_val,
                            normalized_value=None,
                            sample_values=sample_values,
                            sample_ids=sample_ids,
                        )
                    )

                # Back-fill normalized_value relative to the control mean.
                for t in trajectory:
                    if (
                        control_mean is not None
                        and control_mean != 0.0
                        and t.mean_value is not None
                    ):
                        t.normalized_value = t.mean_value / control_mean

                study_datasets.append(
                    schemas.DatasetTrajectory(
                        dataset_id=dataset.id,
                        dataset_name=dataset.name,
                        modality=dataset.modality,
                        time_unit=dataset.time_unit,
                        feature_id=feature.id,
                        feature_name=feature.name,
                        feature_type=feature.feature_type,
                        trajectory=trajectory,
                    )
                )

        results.append(
            schemas.StudyTrajectory(
                study_id=study.id,
                study_name=study.name,
                datasets=study_datasets,
            )
        )

    return schemas.FeatureTrajectoryResponse(
        feature_name=feature_name,
        total_datasets=len(dataset_ids),
        results=results,
    )


# ---------------------------------------------------------------------------
# Curator Dashboard endpoints
# ---------------------------------------------------------------------------

# Ontology keys that are expected to be filled in for a "complete" study.
# The completeness score is the fraction of these keys that are present and
# non-null in the study's ``ontology`` JSONB column.
_ONTOLOGY_EXPECTED_KEYS: frozenset = frozenset({"ncbi_taxon_id", "disease", "tissue", "cell_type"})


def _ontology_completeness(ontology: dict | None) -> float:
    """Return a completeness score in [0.0, 1.0] for the given ontology dict."""
    if not ontology:
        return 0.0
    present = sum(1 for k in _ONTOLOGY_EXPECTED_KEYS if k in ontology and ontology[k] is not None)
    return round(present / len(_ONTOLOGY_EXPECTED_KEYS), 2)


@app.get("/admin/curation", response_model=dict[str, Any])
async def get_curation_dashboard(
    _: None = Depends(require_admin_key),
    session: AsyncSession = Depends(get_session),
):
    """Return all ingested studies with per-dataset QA/QC status and ontology
    completeness scores for the curator dashboard.

    Each row includes the study's active (non-archived, non-deleted) datasets
    and a computed ``ontology_completeness`` score that reflects how many of the
    expected ontology keys (``ncbi_taxon_id``, ``disease``, ``tissue``,
    ``cell_type``) are present and non-null.
    """
    stmt = (
        select(models.Study)
        .where(models.Study.is_deleted.is_(False))
        .order_by(asc(models.Study.id))
        .options(selectinload(models.Study.datasets))
    )
    result = await session.execute(stmt)
    studies = result.scalars().all()

    rows = []
    for study in studies:
        active_datasets = [d for d in study.datasets if not d.is_deleted and not d.is_archived]
        rows.append(
            schemas.StudyCurationRow(
                id=study.id,
                name=study.name,
                description=study.description,
                ontology=study.ontology,
                accessions=study.accessions,
                created_at=study.created_at,
                datasets=[schemas.DatasetCurationInfo.model_validate(d) for d in active_datasets],
                ontology_completeness=_ontology_completeness(study.ontology),
            ).model_dump()
        )

    return {"data": rows}


@app.patch("/admin/studies/{study_id}/ontology", response_model=dict[str, Any])
async def update_study_ontology(
    study_id: int,
    body: schemas.OntologyUpdateRequest,
    user: str = Depends(require_admin_key),
    session: AsyncSession = Depends(get_session),
):
    """Replace the ontology JSONB for a study and return the updated record.

    This endpoint is used by the curator dashboard to correct ontology tags
    (e.g., updating a MONDO disease code or adding a missing tissue term).
    The entire ``ontology`` object is replaced; partial updates are not
    supported to keep the semantics simple and auditable.
    """
    stmt = select(models.Study).where(
        models.Study.id == study_id,
        models.Study.is_deleted.is_(False),
    )
    result = await session.execute(stmt)
    study = result.scalar_one_or_none()
    if study is None:
        raise HTTPException(status_code=404, detail="Study not found")

    old_state = audit.snapshot(study)
    study.ontology = body.ontology
    study.updated_at = datetime.now(UTC).replace(tzinfo=None)
    await audit.record(
        session,
        table_name="studies",
        record_id=study.id,
        operation="UPDATE",
        user_id=user,
        old_data=old_state,
        new_data=audit.snapshot(study),
    )
    await session.commit()
    await session.refresh(study)

    return schemas.OntologyUpdateResponse(
        id=study.id,
        ontology=study.ontology,
        ontology_completeness=_ontology_completeness(study.ontology),
    ).model_dump()


# ---------------------------------------------------------------------------
# Audit log endpoint
# ---------------------------------------------------------------------------


@app.get("/audit-logs", response_model=dict[str, Any])
async def list_audit_logs(
    table_name: str | None = Query(None, description="Filter by table name"),
    record_id: int | None = Query(None, description="Filter by record ID"),
    limit: int = Query(50, gt=0, le=200),
    cursor: int | None = Query(None),
    _: str = Depends(require_admin_key),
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
