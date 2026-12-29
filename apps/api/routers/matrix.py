"""Dataset matrix view and export."""

from __future__ import annotations

import csv
import functools
import io
import json
import re
import tempfile
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import manifest_schema
import models
import packkit
import schemas
from database import get_session

router = APIRouter()


@functools.cache
def _export_manifest_models():
    return manifest_schema.build(packkit.select("all"))


@router.get("/datasets/{dataset_id}/matrix", response_model=schemas.MatrixResponse)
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


@router.get("/datasets/{dataset_id}/export")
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
        # Check against every installed pack, not only the enabled ones: the data is
        # in the database, and switching a pack off must not block its export.
        _export_manifest_models().StudyManifest.model_validate(manifest_dict)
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
