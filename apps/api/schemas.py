"""
Pydantic models used to serialise responses and validate request bodies.

These schemas decouple the external API surface from the internal
database representations, allowing us to evolve the persistence layer
without breaking clients.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditLog(BaseModel):
    id: int
    table_name: str
    record_id: int
    operation: str
    old_data: dict[str, Any] | None = None
    new_data: dict[str, Any] | None = None
    changed_at: datetime
    user_id: str | None = None

    model_config = {"from_attributes": True}


class StudyBase(BaseModel):
    name: str
    description: str | None = None


class Study(StudyBase):
    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    publication: dict | None = None
    ontology: dict | None = None
    accessions: dict | None = None
    is_deleted: bool = False
    model_config = {"from_attributes": True}


class StudySummary(BaseModel):
    """Lightweight study representation returned by the GET /search endpoint.

    Only exposes fields relevant to discovery; heavy fields such as
    ``publication`` and ``is_deleted`` are omitted to keep responses lean.
    """

    id: int
    name: str
    description: str | None = None
    ontology: dict[str, Any] | None = None
    accessions: dict[str, Any] | None = None
    created_at: datetime | None = None
    # How well the study matches the text query (higher is better); None when
    # the search had no text query.  Comparable within one backend only.
    relevance: float | None = None

    model_config = {"from_attributes": True}


class DatasetBase(BaseModel):
    name: str
    description: str | None = None
    modality: str


class Dataset(DatasetBase):
    id: int
    study_id: int | None = None
    time_unit: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    is_deleted: bool = False
    status: str | None = None
    version: int = 1
    version_tag: str = "v1"
    is_archived: bool = False
    previous_version_id: int | None = None

    model_config = {"from_attributes": True}


class DatasetDetail(Dataset):
    """Full dataset representation including potentially large QC metrics.

    Use this schema for endpoints where QC information is explicitly requested
    rather than for list/summary endpoints, to avoid inflating response sizes.
    """

    dataset_qc_metrics: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class Timepoint(BaseModel):
    id: int
    label: str
    time_value: datetime | None = None
    description: str | None = None

    model_config = {"from_attributes": True}


class SampleBase(BaseModel):
    name: str
    description: str | None = None
    sample_type: str | None = None
    timepoint_id: int | None = None


class Sample(SampleBase):
    id: int
    dataset_id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    meta: dict | None = None
    timepoint: Timepoint | None = None

    model_config = {"from_attributes": True}


class FeatureBase(BaseModel):
    name: str
    description: str | None = None
    feature_type: str


class Feature(FeatureBase):
    id: int
    dataset_id: int
    meta: dict | None = None

    model_config = {"from_attributes": True}


class Measurement(BaseModel):
    id: int
    sample_id: int
    feature_id: int
    timepoint_id: int | None = None
    value: float
    unit: str | None = None
    measurement_type: str | None = None
    created_at: datetime | None = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class MatrixSample(BaseModel):
    id: int
    name: str
    timepoint_id: int | None = None

    model_config = {"from_attributes": True}


class MatrixFeature(BaseModel):
    id: int
    name: str
    feature_type: str

    model_config = {"from_attributes": True}


class MatrixTimepoint(BaseModel):
    id: int
    label: str

    model_config = {"from_attributes": True}


class MatrixPagination(BaseModel):
    limit: int
    offset: int
    total_features: int
    next_offset: int | None = None


class MatrixResponse(BaseModel):
    dataset_id: int
    timepoints: list[MatrixTimepoint]
    features: list[MatrixFeature]
    samples: list[MatrixSample]
    # Flat 1D array in feature-major (row-major) order: features[i] × samples[j].
    # Length == len(features) * len(samples). None where no measurement exists.
    measurements: list[float | None]
    pagination: MatrixPagination


# ---------------------------------------------------------------------------
# Global Gene/Feature Search – trajectory response schemas
# ---------------------------------------------------------------------------


class TimepointTrajectory(BaseModel):
    """Expression summary for a single timepoint within one feature-dataset pair.

    ``mean_value`` is the arithmetic mean of all sample values at this timepoint.
    ``normalized_value`` compares it with the baseline timepoint's mean, as the
    dataset's ``normalization`` says: their ratio on a linear scale, their
    difference on a log scale.  Both are ``None`` when there are no
    measurements at this timepoint; ``normalized_value`` is also ``None`` when
    there is no usable baseline (``normalization.reason`` says why).
    ``is_control`` marks the baseline timepoint.
    """

    timepoint_id: int
    timepoint_label: str
    time_value: datetime | None = None
    is_control: bool
    mean_value: float | None = None
    normalized_value: float | None = None
    sample_values: list[float | None]
    sample_ids: list[int]

    model_config = {"from_attributes": True}


class TrajectoryNormalization(BaseModel):
    """How the trajectory of one dataset was normalized."""

    baseline: str = Field(description="first_timepoint, none, or a timepoint label")
    scale: str = Field(description="linear (ratio to the baseline) or log (difference)")
    source: str = Field(
        description="Where the scale came from: query, pack (the measurement type's "
        "pack), or default (linear)"
    )
    baseline_timepoint_id: int | None = None
    reason: str | None = Field(None, description="Why normalized values are null, when they are")


class DatasetTrajectory(BaseModel):
    """Expression trajectory of a single feature across all timepoints in one dataset."""

    dataset_id: int
    dataset_name: str
    modality: str
    time_unit: str | None = None
    feature_id: int
    feature_name: str
    feature_type: str
    normalization: TrajectoryNormalization
    trajectory: list[TimepointTrajectory]

    model_config = {"from_attributes": True}


class StudyTrajectory(BaseModel):
    """All dataset trajectories for a queried feature within one study."""

    study_id: int
    study_name: str
    datasets: list[DatasetTrajectory]

    model_config = {"from_attributes": True}


class FeatureTrajectoryResponse(BaseModel):
    """Unified cross-study expression trajectory for a queried feature name.

    ``total_datasets`` reflects the number of active (non-deleted, non-archived)
    datasets that contain at least one feature matching ``feature_name``.
    """

    feature_name: str
    total_datasets: int
    results: list[StudyTrajectory]


# ---------------------------------------------------------------------------
# Curator Dashboard schemas
# ---------------------------------------------------------------------------


class DatasetCurationInfo(BaseModel):
    """Lightweight dataset record used in the curator dashboard.

    Includes QC status and metrics so curators can assess data quality at a
    glance without navigating to individual dataset detail pages.
    """

    id: int
    name: str
    modality: str
    status: str | None = None
    version: int = 1
    version_tag: str = "v1"
    is_archived: bool = False
    dataset_qc_metrics: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class StudyCurationRow(BaseModel):
    """Per-study row returned by the curator dashboard endpoint.

    ``ontology_completeness`` is a server-computed score in [0.0, 1.0] that
    reflects how many of the expected ontology keys are present and non-null.
    """

    id: int
    name: str
    description: str | None = None
    ontology: dict[str, Any] | None = None
    accessions: dict[str, Any] | None = None
    created_at: datetime | None = None
    datasets: list[DatasetCurationInfo] = []
    ontology_completeness: float = 0.0


class OntologyUpdateRequest(BaseModel):
    """Request body for patching a study's ontology JSONB column."""

    ontology: dict[str, Any]


class OntologyUpdateResponse(BaseModel):
    """Response returned after a successful ontology patch."""

    id: int
    ontology: dict[str, Any] | None = None
    ontology_completeness: float = 0.0
