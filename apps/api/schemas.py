"""
Pydantic models used to serialise responses and validate request bodies.

These schemas decouple the external API surface from the internal
database representations, allowing us to evolve the persistence layer
without breaking clients.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class AuditLog(BaseModel):
    id: int
    table_name: str
    record_id: int
    operation: str
    old_data: Optional[Dict[str, Any]] = None
    new_data: Optional[Dict[str, Any]] = None
    changed_at: datetime
    user_id: Optional[str] = None

    model_config = {"from_attributes": True}


class StudyBase(BaseModel):
    name: str
    description: Optional[str] = None


class Study(StudyBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    publication: Optional[dict] = None
    ontology: Optional[dict] = None
    accessions: Optional[dict] = None
    is_deleted: bool = False
    model_config = {"from_attributes": True}


class StudySummary(BaseModel):
    """Lightweight study representation returned by the GET /search endpoint.

    Only exposes fields relevant to discovery; heavy fields such as
    ``publication`` and ``is_deleted`` are omitted to keep responses lean.
    """

    id: int
    name: str
    description: Optional[str] = None
    ontology: Optional[Dict[str, Any]] = None
    accessions: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class DatasetBase(BaseModel):
    name: str
    description: Optional[str] = None
    modality: str


class Dataset(DatasetBase):
    id: int
    study_id: Optional[int] = None
    time_unit: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    is_deleted: bool = False
    status: Optional[str] = None
    version: int = 1
    version_tag: str = "v1"
    is_archived: bool = False
    previous_version_id: Optional[int] = None

    model_config = {"from_attributes": True}


class DatasetDetail(Dataset):
    """Full dataset representation including potentially large QC metrics.

    Use this schema for endpoints where QC information is explicitly requested
    rather than for list/summary endpoints, to avoid inflating response sizes.
    """

    dataset_qc_metrics: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class Timepoint(BaseModel):
    id: int
    label: str
    time_value: Optional[datetime] = None
    description: Optional[str] = None

    model_config = {"from_attributes": True}


class SampleBase(BaseModel):
    name: str
    description: Optional[str] = None
    sample_type: Optional[str] = None
    timepoint_id: Optional[int] = None


class Sample(SampleBase):
    id: int
    dataset_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    meta: Optional[dict] = None
    timepoint: Optional[Timepoint] = None

    model_config = {"from_attributes": True}


class FeatureBase(BaseModel):
    name: str
    description: Optional[str] = None
    feature_type: str


class Feature(FeatureBase):
    id: int
    dataset_id: int
    meta: Optional[dict] = None

    model_config = {"from_attributes": True}


class Measurement(BaseModel):
    id: int
    sample_id: int
    feature_id: int
    timepoint_id: Optional[int] = None
    value: float
    unit: Optional[str] = None
    measurement_type: Optional[str] = None
    created_at: Optional[datetime] = None
    is_deleted: bool = False

    model_config = {"from_attributes": True}


class MatrixSample(BaseModel):
    id: int
    name: str
    timepoint_id: Optional[int] = None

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
    next_offset: Optional[int] = None


class MatrixResponse(BaseModel):
    dataset_id: int
    timepoints: List[MatrixTimepoint]
    features: List[MatrixFeature]
    samples: List[MatrixSample]
    # Flat 1D array in feature-major (row-major) order: features[i] × samples[j].
    # Length == len(features) * len(samples). None where no measurement exists.
    measurements: List[Optional[float]]
    pagination: MatrixPagination


# ---------------------------------------------------------------------------
# Global Gene/Feature Search – trajectory response schemas
# ---------------------------------------------------------------------------


class TimepointTrajectory(BaseModel):
    """Expression summary for a single timepoint within one feature-dataset pair.

    ``mean_value`` is the arithmetic mean of all sample values at this timepoint.
    ``normalized_value`` is ``mean_value`` divided by the control timepoint mean
    (the first chronological timepoint in the dataset).  Both fields are ``None``
    when there are no measurements at this timepoint. ``normalized_value`` may
    also be ``None`` when the control timepoint mean is missing or zero, even if
    ``mean_value`` is present.
    """

    timepoint_id: int
    timepoint_label: str
    time_value: Optional[datetime] = None
    is_control: bool
    mean_value: Optional[float] = None
    normalized_value: Optional[float] = None
    sample_values: List[Optional[float]]
    sample_ids: List[int]

    model_config = {"from_attributes": True}


class DatasetTrajectory(BaseModel):
    """Expression trajectory of a single feature across all timepoints in one dataset."""

    dataset_id: int
    dataset_name: str
    modality: str
    time_unit: Optional[str] = None
    feature_id: int
    feature_name: str
    feature_type: str
    trajectory: List[TimepointTrajectory]

    model_config = {"from_attributes": True}


class StudyTrajectory(BaseModel):
    """All dataset trajectories for a queried feature within one study."""

    study_id: int
    study_name: str
    datasets: List[DatasetTrajectory]

    model_config = {"from_attributes": True}


class FeatureTrajectoryResponse(BaseModel):
    """Unified cross-study expression trajectory for a queried feature name.

    ``total_datasets`` reflects the number of active (non-deleted, non-archived)
    datasets that contain at least one feature matching ``feature_name``.
    """

    feature_name: str
    total_datasets: int
    results: List[StudyTrajectory]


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
    status: Optional[str] = None
    version: int = 1
    version_tag: str = "v1"
    is_archived: bool = False
    dataset_qc_metrics: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class StudyCurationRow(BaseModel):
    """Per-study row returned by the curator dashboard endpoint.

    ``ontology_completeness`` is a server-computed score in [0.0, 1.0] that
    reflects how many of the expected ontology keys are present and non-null.
    """

    id: int
    name: str
    description: Optional[str] = None
    ontology: Optional[Dict[str, Any]] = None
    accessions: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    datasets: List[DatasetCurationInfo] = []
    ontology_completeness: float = 0.0


class OntologyUpdateRequest(BaseModel):
    """Request body for patching a study's ontology JSONB column."""

    ontology: Dict[str, Any]


class OntologyUpdateResponse(BaseModel):
    """Response returned after a successful ontology patch."""

    id: int
    ontology: Optional[Dict[str, Any]] = None
    ontology_completeness: float = 0.0
