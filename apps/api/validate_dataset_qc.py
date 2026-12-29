"""
Dataset QA validation pipeline.

Computes summary statistics for a time-series measurement matrix and stores
the results as structured JSONB in the ``dataset_qc_metrics`` column on the
datasets table.  If the sparsity of the matrix exceeds
the QC_MISSING_THRESHOLD_PCT setting (default 50 %), the dataset ``status`` is set to
``requires_curator_review``; otherwise it is set to ``ok``.

Typical usage::

    from validate_dataset_qc import run_qc_pipeline
    qc_metrics = await run_qc_pipeline(session, dataset_id, matrix_df)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

import models
from config import get_settings

logger = logging.getLogger("validate_dataset_qc")

# Sparsity percentage above which a dataset is flagged for curator review.
#: Default of the QC_MISSING_THRESHOLD_PCT setting (config.Settings).
SPARSITY_THRESHOLD_PCT: float = 50.0

STATUS_OK = "ok"
STATUS_REQUIRES_CURATOR_REVIEW = "requires_curator_review"

# Cap on the number of outlier records stored in JSONB to prevent extremely
# large payloads for very dense matrices with many marginal deviations.
_MAX_OUTLIERS = 100


def compute_qc_metrics(matrix_df: pd.DataFrame) -> dict[str, Any]:
    """Compute QA summary statistics for a measurement matrix.

    Parameters
    ----------
    matrix_df:
        DataFrame where **rows** represent features and **columns** represent
        samples (timepoints).  Values are expected to be floats; ``NaN``
        indicates a missing measurement.

    Returns
    -------
    dict
        Structured QA metrics suitable for storage as JSONB::

            {
                "sparsity_pct": 15.5,
                "n_features": 100,
                "n_samples": 50,
                "n_total_cells": 5000,
                "n_missing_cells": 775,
                "feature_stats": {
                    "mean_of_means": 2.5,
                    "mean_of_variances": 1.2,
                    "per_feature": {
                        "<feature_name>": {
                            "mean": 2.5,
                            "variance": 1.2,
                            "n_non_null": 48
                        }
                    }
                },
                "severe_outliers": [
                    {
                        "feature": "GENE1",
                        "sample": "S1",
                        "value": 999.9,
                        "z_score": 4.5
                    }
                ],
                "computed_at": "2026-03-25T02:22:21+00:00"
            }
    """
    n_features, n_samples = matrix_df.shape
    n_total_cells = n_features * n_samples
    n_missing = int(matrix_df.isna().sum().sum())
    sparsity_pct = round(n_missing / n_total_cells * 100, 4) if n_total_cells > 0 else 0.0

    # Per-feature statistics across all samples (timepoints).
    feature_means = matrix_df.mean(axis=1)
    feature_variances = matrix_df.var(axis=1, ddof=1)
    feature_counts = matrix_df.count(axis=1)

    per_feature: dict[str, dict] = {}
    for feat in matrix_df.index:
        mean_val = feature_means[feat]
        var_val = feature_variances[feat]
        per_feature[str(feat)] = {
            "mean": float(mean_val) if pd.notna(mean_val) else None,
            "variance": float(var_val) if pd.notna(var_val) else None,
            "n_non_null": int(feature_counts[feat]),
        }

    # Severe outlier detection: |z-score| > 3 within each feature row.
    severe_outliers: list[dict] = []
    for feat in matrix_df.index:
        row = matrix_df.loc[feat].dropna()
        if len(row) < 3:
            # Need at least 3 points to compute a meaningful z-score.
            continue
        mean = row.mean()
        std = row.std(ddof=1)
        if std == 0:
            continue
        z_scores = (row - mean) / std
        for sample, z in z_scores.items():
            if abs(z) > 3.0:
                severe_outliers.append(
                    {
                        "feature": str(feat),
                        "sample": str(sample),
                        "value": float(matrix_df.loc[feat, sample]),
                        "z_score": round(float(z), 4),
                    }
                )

    # Summary-level aggregates across all features.
    global_mean_of_means = (
        float(feature_means.mean()) if n_features > 0 and feature_means.notna().any() else None
    )
    global_mean_of_variances = (
        float(feature_variances.mean())
        if n_features > 0 and feature_variances.notna().any()
        else None
    )

    return {
        "sparsity_pct": sparsity_pct,
        "n_features": n_features,
        "n_samples": n_samples,
        "n_total_cells": n_total_cells,
        "n_missing_cells": n_missing,
        "feature_stats": {
            "mean_of_means": global_mean_of_means,
            "mean_of_variances": global_mean_of_variances,
            "per_feature": per_feature,
        },
        "severe_outliers": severe_outliers[:_MAX_OUTLIERS],
        "computed_at": datetime.now(tz=UTC).isoformat(),
    }


async def run_qc_pipeline(
    session: AsyncSession,
    dataset_id: int,
    matrix_df: pd.DataFrame,
) -> dict[str, Any]:
    """Compute QA metrics for a single dataset and persist them.

    Fetches the dataset row, computes QA metrics from *matrix_df*, writes the
    metrics to ``dataset_qc_metrics``, and sets ``status`` to
    ``requires_curator_review`` when sparsity exceeds the
    QC_MISSING_THRESHOLD_PCT setting (default 50 %), otherwise ``ok``.

    Parameters
    ----------
    session:
        Active async SQLAlchemy session.  The session is committed before
        returning so that the QA state is immediately visible to other readers.
    dataset_id:
        Primary key of the dataset row to update.
    matrix_df:
        Pre-validated measurement matrix (features × samples).

    Returns
    -------
    dict
        The computed QA metrics dict (same value that was stored in the DB).

    Raises
    ------
    RuntimeError
        If the dataset row cannot be found.
    """
    logger.info(
        "Running QA pipeline for dataset id=%s (shape=%d×%d)",
        dataset_id,
        *matrix_df.shape,
    )

    qc_metrics = compute_qc_metrics(matrix_df)
    sparsity = qc_metrics["sparsity_pct"]
    threshold = get_settings().qc_missing_threshold_pct
    new_status = STATUS_REQUIRES_CURATOR_REVIEW if sparsity > threshold else STATUS_OK

    dataset = await session.get(models.Dataset, dataset_id)
    if dataset is None:
        raise RuntimeError(f"Dataset id={dataset_id} not found; cannot store QA metrics.")

    dataset.dataset_qc_metrics = qc_metrics
    dataset.status = new_status
    await session.commit()

    if new_status == STATUS_REQUIRES_CURATOR_REVIEW:
        logger.warning(
            "Dataset id=%s flagged as '%s' (sparsity=%.2f%% > %.0f%% threshold).",
            dataset_id,
            STATUS_REQUIRES_CURATOR_REVIEW,
            sparsity,
            threshold,
        )
    else:
        logger.info(
            "Dataset id=%s QA passed (sparsity=%.2f%%).",
            dataset_id,
            sparsity,
        )

    return qc_metrics
