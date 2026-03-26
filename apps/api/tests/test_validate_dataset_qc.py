"""
Tests for the dataset QA validation pipeline.

Unit-tests cover ``compute_qc_metrics`` in isolation (no database required).
Integration tests exercise ``run_qc_pipeline`` against the in-memory SQLite
backend provided by the shared test fixtures.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api import models
from apps.api.validate_dataset_qc import (
    SPARSITY_THRESHOLD_PCT,
    STATUS_OK,
    STATUS_REQUIRES_CURATOR_REVIEW,
    compute_qc_metrics,
    run_qc_pipeline,
)


# ---------------------------------------------------------------------------
# Unit tests for compute_qc_metrics (no DB involved)
# ---------------------------------------------------------------------------


def test_compute_qc_metrics_no_missing():
    """Dense matrix: sparsity should be 0 and per-feature stats populated."""
    data = {
        "S1": [1.0, 2.0, 3.0],
        "S2": [2.0, 3.0, 4.0],
        "S3": [3.0, 4.0, 5.0],
    }
    df = pd.DataFrame(data, index=["F1", "F2", "F3"])
    metrics = compute_qc_metrics(df)

    assert metrics["sparsity_pct"] == 0.0
    assert metrics["n_features"] == 3
    assert metrics["n_samples"] == 3
    assert metrics["n_total_cells"] == 9
    assert metrics["n_missing_cells"] == 0
    assert "feature_stats" in metrics
    assert "per_feature" in metrics["feature_stats"]
    assert "F1" in metrics["feature_stats"]["per_feature"]
    assert "computed_at" in metrics
    assert isinstance(metrics["severe_outliers"], list)


def test_compute_qc_metrics_with_missing():
    """Sparse matrix: sparsity reflects the NaN proportion."""
    data = {
        "S1": [1.0, None, 3.0],
        "S2": [None, None, 4.0],
    }
    df = pd.DataFrame(data, index=["F1", "F2", "F3"])
    metrics = compute_qc_metrics(df)

    # 3 missing out of 6 cells → 50 %
    assert metrics["n_missing_cells"] == 3
    assert metrics["sparsity_pct"] == pytest.approx(50.0)


def test_compute_qc_metrics_feature_stats():
    """Per-feature mean and variance are computed correctly."""
    data = {"S1": [1.0, 10.0], "S2": [3.0, 10.0], "S3": [2.0, 10.0]}
    df = pd.DataFrame(data, index=["F1", "F2"])
    metrics = compute_qc_metrics(df)

    f1_stats = metrics["feature_stats"]["per_feature"]["F1"]
    assert f1_stats["mean"] == pytest.approx(2.0)
    assert f1_stats["n_non_null"] == 3

    f2_stats = metrics["feature_stats"]["per_feature"]["F2"]
    assert f2_stats["mean"] == pytest.approx(10.0)
    assert f2_stats["variance"] == pytest.approx(0.0)


def test_compute_qc_metrics_global_aggregates():
    """mean_of_means and mean_of_variances are populated for non-empty matrices."""
    data = {"S1": [1.0, 3.0], "S2": [3.0, 5.0]}
    df = pd.DataFrame(data, index=["F1", "F2"])
    metrics = compute_qc_metrics(df)

    assert metrics["feature_stats"]["mean_of_means"] is not None
    assert metrics["feature_stats"]["mean_of_variances"] is not None


def test_compute_qc_metrics_severe_outliers():
    """Values with |z-score| > 3 are reported as severe outliers."""
    # 19 zeros + 1 extreme value: z-score for the outlier ≈ 4.25
    values = [0.0] * 19 + [100.0]
    data = {f"S{i}": [v] for i, v in enumerate(values)}
    df = pd.DataFrame(data, index=["F1"])
    metrics = compute_qc_metrics(df)

    assert len(metrics["severe_outliers"]) >= 1
    outlier = metrics["severe_outliers"][0]
    assert outlier["feature"] == "F1"
    assert outlier["value"] == pytest.approx(100.0)
    assert outlier["z_score"] > 3.0


def test_compute_qc_metrics_no_outliers_few_samples():
    """Rows with fewer than 3 non-null values are skipped for outlier detection."""
    data = {"S1": [1.0], "S2": [100.0]}
    df = pd.DataFrame(data, index=["F1"])
    metrics = compute_qc_metrics(df)

    # Only 2 non-null values; outlier detection requires >= 3.
    assert metrics["severe_outliers"] == []


def test_compute_qc_metrics_empty():
    """Empty matrix does not raise and returns zero sparsity."""
    df = pd.DataFrame()
    metrics = compute_qc_metrics(df)

    assert metrics["sparsity_pct"] == 0.0
    assert metrics["n_total_cells"] == 0
    assert metrics["severe_outliers"] == []


# ---------------------------------------------------------------------------
# Integration tests for run_qc_pipeline (uses in-memory SQLite via fixtures)
# ---------------------------------------------------------------------------


async def _make_dataset(db: AsyncSession, name: str, modality: str = "time_series") -> models.Dataset:
    """Helper: create a Study + Dataset and return the flushed Dataset."""
    study = models.Study(
        name=f"Study for {name}",
        description="auto-created by test",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(study)
    await db.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name=name,
        modality=modality,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(dataset)
    await db.commit()
    return dataset


@pytest.mark.asyncio
async def test_run_qc_pipeline_ok_status(db_session: AsyncSession):
    """Low-sparsity matrix produces status='ok'."""
    dataset = await _make_dataset(db_session, "QC Low Sparsity")

    data = {"S1": [1.0, 2.0], "S2": [3.0, 4.0]}
    df = pd.DataFrame(data, index=["F1", "F2"])

    qc = await run_qc_pipeline(db_session, dataset.id, df)

    assert qc["sparsity_pct"] == 0.0
    await db_session.refresh(dataset)
    assert dataset.status == STATUS_OK
    assert dataset.dataset_qc_metrics is not None
    assert dataset.dataset_qc_metrics["sparsity_pct"] == 0.0


@pytest.mark.asyncio
async def test_run_qc_pipeline_requires_curator_review(db_session: AsyncSession):
    """High-sparsity matrix (> 50 %) produces status='requires_curator_review'."""
    dataset = await _make_dataset(db_session, "QC High Sparsity")

    # 4 out of 6 cells are missing → ~66.7 % sparsity
    data = {"S1": [1.0, None, None], "S2": [None, None, 2.0]}
    df = pd.DataFrame(data, index=["F1", "F2", "F3"])

    qc = await run_qc_pipeline(db_session, dataset.id, df)

    assert qc["sparsity_pct"] > SPARSITY_THRESHOLD_PCT
    await db_session.refresh(dataset)
    assert dataset.status == STATUS_REQUIRES_CURATOR_REVIEW


@pytest.mark.asyncio
async def test_run_qc_pipeline_metrics_stored(db_session: AsyncSession):
    """QA metrics JSONB contains all expected top-level keys."""
    dataset = await _make_dataset(db_session, "QC Metrics Keys")

    data = {"S1": [1.0, 2.0], "S2": [3.0, 4.0]}
    df = pd.DataFrame(data, index=["F1", "F2"])

    await run_qc_pipeline(db_session, dataset.id, df)
    await db_session.refresh(dataset)

    stored = dataset.dataset_qc_metrics
    for key in (
        "sparsity_pct",
        "n_features",
        "n_samples",
        "n_total_cells",
        "n_missing_cells",
        "feature_stats",
        "severe_outliers",
        "computed_at",
    ):
        assert key in stored, f"Missing key '{key}' in dataset_qc_metrics"


@pytest.mark.asyncio
async def test_run_qc_pipeline_missing_dataset_raises(db_session: AsyncSession):
    """run_qc_pipeline raises RuntimeError for a non-existent dataset id."""
    df = pd.DataFrame({"S1": [1.0]}, index=["F1"])
    with pytest.raises(RuntimeError, match="not found"):
        await run_qc_pipeline(db_session, dataset_id=999999, matrix_df=df)


@pytest.mark.asyncio
async def test_run_qc_pipeline_exact_threshold_is_ok(db_session: AsyncSession):
    """Sparsity exactly equal to the threshold is NOT flagged (strictly > required)."""
    dataset = await _make_dataset(db_session, "QC Exact Threshold")

    # 3 out of 6 cells missing → exactly 50.0 % sparsity
    data = {"S1": [1.0, None, 3.0], "S2": [None, None, 4.0]}
    df = pd.DataFrame(data, index=["F1", "F2", "F3"])

    qc = await run_qc_pipeline(db_session, dataset.id, df)

    assert qc["sparsity_pct"] == pytest.approx(50.0)
    await db_session.refresh(dataset)
    # Exactly 50 % should not trigger the review flag (threshold is > 50 %)
    assert dataset.status == STATUS_OK
