"""Tests for Pydantic schemas."""
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import schemas


class TestStudySchema:
    def test_basic_creation(self):
        s = schemas.Study(id=1, name="Test Study")
        assert s.id == 1
        assert s.name == "Test Study"
        assert s.description is None

    def test_with_description(self):
        s = schemas.Study(id=2, name="Study 2", description="A description")
        assert s.description == "A description"

    def test_from_attributes(self):
        class OrmLike:
            id = 10
            name = "ORM Study"
            description = None
            created_at = None
            updated_at = None

        s = schemas.Study.model_validate(OrmLike(), from_attributes=True)
        assert s.id == 10
        assert s.name == "ORM Study"


class TestDatasetSchema:
    def test_basic_creation(self):
        d = schemas.Dataset(id=1, name="Dataset 1", modality="rna_seq")
        assert d.id == 1
        assert d.modality == "rna_seq"

    def test_optional_study_id(self):
        d = schemas.Dataset(id=1, name="Dataset 1", modality="ptm")
        assert d.study_id is None


class TestSampleSchema:
    def test_basic_creation(self):
        s = schemas.Sample(id=1, name="Sample A", dataset_id=1)
        assert s.id == 1
        assert s.timepoint is None

    def test_with_timepoint(self):
        tp = schemas.Timepoint(id=5, label="T0")
        s = schemas.Sample(id=1, name="Sample A", dataset_id=1, timepoint=tp)
        assert s.timepoint is not None
        assert s.timepoint.label == "T0"


class TestJobSchema:
    def test_job_no_logs(self):
        """Base Job schema must not include a logs field."""
        j = schemas.Job(id=1, dataset_id=None, job_type="global_alignment", status="queued")
        assert not hasattr(j, "logs") or not j.model_fields.get("logs")

    def test_job_create(self):
        jc = schemas.JobCreate(
            job_type="global_alignment",
            input_sequence_a="ACGT",
            input_sequence_b="TGCA",
        )
        assert jc.job_type == "global_alignment"
        assert jc.dataset_id is None

    def test_job_detail_has_logs(self):
        jd = schemas.JobDetail(
            id=1,
            dataset_id=None,
            job_type="lcs",
            status="completed",
            logs=[{"timestamp": datetime.utcnow(), "level": "info", "message": "done"}],
        )
        assert jd.logs is not None
        assert len(jd.logs) == 1

    def test_from_attributes(self):
        class OrmJob:
            id = 1
            dataset_id = None
            job_type = "lcs"
            status = "queued"
            created_at = None
            started_at = None
            completed_at = None
            result_file_id = None
            error_message = None

        j = schemas.Job.model_validate(OrmJob(), from_attributes=True)
        assert j.id == 1
        assert j.status == "queued"


class TestMeasurementSchema:
    def test_basic(self):
        m = schemas.Measurement(
            id=1,
            sample_id=1,
            feature_id=2,
            value=3.14,
        )
        assert m.value == 3.14
        assert m.timepoint_id is None
