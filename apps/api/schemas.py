"""
Pydantic models used to serialise responses and validate request bodies.

These schemas decouple the external API surface from the internal
database representations, allowing us to evolve the persistence layer
without breaking clients.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field


class StudyBase(BaseModel):
    name: str
    description: Optional[str] = None


class Study(StudyBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class DatasetBase(BaseModel):
    name: str
    description: Optional[str] = None
    modality: str


class Dataset(DatasetBase):
    id: int
    study_id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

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

    model_config = {"from_attributes": True}


class JobCreate(BaseModel):
    dataset_id: Optional[int] = None
    job_type: str = Field(..., description="Type of alignment job: global_alignment, local_alignment, or lcs")
    input_sequence_a: str
    input_sequence_b: str
    params: Optional[dict[str, str]] = None


class Job(BaseModel):
    id: int
    dataset_id: Optional[int]
    job_type: str
    status: str
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result_file_id: Optional[int] = None
    error_message: Optional[str] = None
    logs: Optional[List[dict]] = None

    model_config = {"from_attributes": True}

class JobDetail(Job):
    logs: Optional[List[dict]] = None