"""Cross-study feature trajectories."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import asc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

import models
import packkit
import schemas
from database import get_session

router = APIRouter()


@router.get("/features/trajectory", response_model=schemas.FeatureTrajectoryResponse)
async def get_feature_trajectory(
    feature_name: str = Query(..., description="Feature name to search for (e.g. TP53)."),
    measurement_type: str | None = Query(
        None,
        description="Restrict to a specific measurement type (e.g. rna_tpm, rna_count).",
    ),
    baseline: str = Query(
        "first_timepoint",
        min_length=1,
        description=(
            "Timepoint to normalize against: first_timepoint (default), none (no "
            "normalization), or the label of a timepoint (a named condition, e.g. ctrl)."
        ),
    ),
    scale: Literal["linear", "log"] | None = Query(
        None,
        description=(
            "linear: normalized = mean / baseline mean; log (values already on a log "
            "scale): normalized = mean - baseline mean. Default: the scale the pack "
            "declares for the measurement type, else linear."
        ),
    ),
    session: AsyncSession = Depends(get_session),
):
    """Global Gene/Feature Search.

    Returns the expression trajectory of the requested feature across **all**
    public (non-deleted, non-archived) datasets, grouped by study.

    For each matching feature the response includes:

    * Timepoints ordered chronologically (by ``time_value`` then ``id``).
    * Per-timepoint mean expression value averaged across all associated samples.
    * ``normalized_value`` relative to the **baseline** timepoint (``baseline``:
      the first timepoint by default, a named one, or none), as a ratio on a
      linear scale or a difference on a log scale (``scale``; by default the
      scale the measurement type's pack declares, else linear).  Each dataset's
      ``normalization`` says what was applied; when the baseline is missing,
      has no values, or is zero on a linear scale, normalized values are
      ``None`` and ``normalization.reason`` says why.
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
    types_by_feature: dict[int, set[str]] = {}
    for m in all_measurements:
        if m.measurement_type is not None:
            types_by_feature.setdefault(m.feature_id, set()).add(m.measurement_type)

    for study_id, (study, ds_map) in sorted(study_index.items()):
        study_datasets: list[schemas.DatasetTrajectory] = []

        for dataset_id, (dataset, features) in sorted(ds_map.items()):
            timepoints = timepoints_by_dataset.get(dataset_id, [])
            control_tp_id, baseline_reason = _baseline_timepoint(baseline, timepoints)

            for feature in features:
                applied_scale, scale_source = _scale_for(
                    scale, measurement_type, types_by_feature.get(feature.id, set())
                )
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

                # Back-fill normalized_value relative to the baseline mean.
                reason = baseline_reason
                if reason is None and control_mean is None:
                    reason = "the baseline timepoint has no values for this feature"
                if reason is None and applied_scale == "linear" and control_mean == 0.0:
                    reason = "the baseline mean is zero, so a ratio is undefined"
                if reason is None:
                    for t in trajectory:
                        if t.mean_value is None:
                            continue
                        if applied_scale == "log":
                            t.normalized_value = t.mean_value - control_mean
                        else:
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
                        normalization=schemas.TrajectoryNormalization(
                            baseline=baseline,
                            scale=applied_scale,
                            source=scale_source,
                            baseline_timepoint_id=control_tp_id,
                            reason=reason,
                        ),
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


def _baseline_timepoint(baseline: str, timepoints: list[Any]) -> tuple[int | None, str | None]:
    """The baseline timepoint's id, or None with the reason there is none."""
    if baseline == "none":
        return None, "baseline is none: no normalization was requested"
    if not timepoints:
        return None, "the dataset has no timepoints"
    if baseline == "first_timepoint":
        return timepoints[0].id, None
    for tp in timepoints:
        if tp.label == baseline:
            return tp.id, None
    return None, f"no timepoint labelled '{baseline}' in this dataset"


def _scale_for(
    requested: str | None, measurement_type: str | None, feature_types: set[str]
) -> tuple[str, str]:
    """The scale to apply and where it came from: query, pack or default."""
    if requested is not None:
        return requested, "query"
    candidate = measurement_type
    if candidate is None and len(feature_types) == 1:
        candidate = next(iter(feature_types))
    declared = packkit.measurement_scale(candidate)
    if declared is not None:
        return declared, "pack"
    return "linear", "default"
