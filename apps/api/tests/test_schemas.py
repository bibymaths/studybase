"""Tests for Pydantic schemas."""
from datetime import datetime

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
