"""Tests for the StudyManifest Pydantic v2 data contracts."""

import pytest
from pydantic import ValidationError

import packkit
from manifest_schema import (
    DatasetManifest,
    FileResource,
    OntologyTerms,
    PublicationMeta,
    RepositoryAccessions,
    StudyManifest,
)

# These tests cover the rules of the three built-in packs together (rna_seq,
# ptm and time_series datasets); with any of them switched off they do not
# apply.  The core manifest is tested in test_manifest_core.py, each pack's
# rules in packs/<name>/tests.
pytestmark = pytest.mark.skipif(
    not {"rnaseq", "ptm", "timeseries"} <= {p.name for p in packkit.enabled()},
    reason="needs the rnaseq, ptm and timeseries packs",
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _base_manifest(**overrides) -> dict:
    """Return a minimal valid manifest dict."""
    data = {
        "study_name": "Test Study",
        "description": "A test study",
        "file_resources": [
            {"filename": "matrix.csv", "file_type": "text/csv"},
        ],
        "datasets": [
            {
                "name": "RNA Dataset",
                "modality": "rna_seq",
                "matrix_file": "matrix.csv",
            }
        ],
        "ontology": {
            "ncbi_taxon_id": 9606,
            "tissue_bto": "BTO:0000567",
        },
        "accessions": {
            "geo": "GSE12345",
        },
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# FileResource
# ---------------------------------------------------------------------------


class TestFileResource:
    def test_valid(self):
        fr = FileResource(filename="matrix.csv", file_type="text/csv")
        assert fr.filename == "matrix.csv"

    def test_invalid_checksum(self):
        with pytest.raises(ValidationError):
            FileResource(filename="f.csv", file_type="text/csv", checksum_md5="bad")

    def test_valid_checksum(self):
        fr = FileResource(
            filename="f.csv",
            file_type="text/csv",
            checksum_md5="d41d8cd98f00b204e9800998ecf8427e",
        )
        assert fr.checksum_md5 is not None


# ---------------------------------------------------------------------------
# DatasetManifest
# ---------------------------------------------------------------------------


class TestDatasetManifest:
    def test_valid_rna_seq(self):
        ds = DatasetManifest(name="ds", modality="rna_seq", matrix_file="m.csv")
        assert ds.modality == "rna_seq"

    def test_valid_time_series_with_unit(self):
        ds = DatasetManifest(
            name="ts", modality="time_series", matrix_file="m.csv", time_unit="hours"
        )
        assert ds.time_unit == "hours"

    def test_time_series_missing_time_unit(self):
        with pytest.raises(ValidationError, match="time_unit is required"):
            DatasetManifest(name="ts", modality="time_series", matrix_file="m.csv")

    def test_invalid_modality(self):
        with pytest.raises(ValidationError):
            DatasetManifest(name="ds", modality="alignment", matrix_file="m.csv")


# ---------------------------------------------------------------------------
# PublicationMeta
# ---------------------------------------------------------------------------


class TestPublicationMeta:
    def test_valid_pmid(self):
        p = PublicationMeta(pmid="1234567")
        assert p.pmid == "1234567"

    def test_invalid_pmid_too_long(self):
        with pytest.raises(ValidationError):
            PublicationMeta(pmid="123456789")  # 9 digits

    def test_valid_doi(self):
        p = PublicationMeta(doi="10.1038/nature12345")
        assert p.doi is not None

    def test_invalid_doi(self):
        with pytest.raises(ValidationError):
            PublicationMeta(doi="not-a-doi")


# ---------------------------------------------------------------------------
# OntologyTerms
# ---------------------------------------------------------------------------


class TestOntologyTerms:
    def test_valid_bto(self):
        o = OntologyTerms(ncbi_taxon_id=9606, tissue_bto="BTO:0000567")
        assert o.tissue_bto == "BTO:0000567"

    def test_invalid_bto_format(self):
        with pytest.raises(ValidationError, match="tissue_bto"):
            OntologyTerms(ncbi_taxon_id=9606, tissue_bto="BTO:123")

    def test_valid_mondo(self):
        o = OntologyTerms(ncbi_taxon_id=9606, disease_mondo="MONDO:0005148")
        assert o.disease_mondo == "MONDO:0005148"

    def test_invalid_mondo_format(self):
        with pytest.raises(ValidationError, match="disease_mondo"):
            OntologyTerms(ncbi_taxon_id=9606, disease_mondo="MONDO:123")

    def test_ncbi_taxon_required(self):
        with pytest.raises(ValidationError):
            OntologyTerms()  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# RepositoryAccessions
# ---------------------------------------------------------------------------


class TestRepositoryAccessions:
    def test_valid_geo(self):
        a = RepositoryAccessions(geo="GSE12345")
        assert a.geo == "GSE12345"

    def test_invalid_geo(self):
        with pytest.raises(ValidationError):
            RepositoryAccessions(geo="GEO12345")

    def test_valid_sra(self):
        a = RepositoryAccessions(sra="SRP123456")
        assert a.sra == "SRP123456"

    def test_invalid_sra(self):
        with pytest.raises(ValidationError):
            RepositoryAccessions(sra="ERR000001")

    def test_valid_pride(self):
        a = RepositoryAccessions(pride="PXD000001")
        assert a.pride == "PXD000001"

    def test_invalid_pride(self):
        with pytest.raises(ValidationError):
            RepositoryAccessions(pride="PRIDE000001")

    def test_valid_proteome_exchange(self):
        a = RepositoryAccessions(proteome_exchange="PXD000001")
        assert a.proteome_exchange == "PXD000001"

    def test_invalid_proteome_exchange(self):
        with pytest.raises(ValidationError):
            RepositoryAccessions(proteome_exchange="PROTEOMX000001")


# ---------------------------------------------------------------------------
# StudyManifest cross-validation
# ---------------------------------------------------------------------------


class TestStudyManifest:
    def test_valid_rna_seq_study(self):
        m = StudyManifest.model_validate(_base_manifest())
        assert m.study_name == "Test Study"

    def test_matrix_file_not_in_file_resources(self):
        data = _base_manifest()
        data["datasets"][0]["matrix_file"] = "missing.csv"
        with pytest.raises(ValidationError, match="matrix_file"):
            StudyManifest.model_validate(data)

    def test_rna_seq_missing_geo_sra(self):
        data = _base_manifest()
        data.pop("accessions", None)
        with pytest.raises(ValidationError, match="GEO"):
            StudyManifest.model_validate(data)

    def test_rna_seq_accessions_satisfied_by_sra(self):
        data = _base_manifest()
        data["accessions"] = {"sra": "SRP123456"}
        m = StudyManifest.model_validate(data)
        assert m.accessions.sra == "SRP123456"

    def test_ptm_missing_pride(self):
        data = _base_manifest()
        data["datasets"] = [{"name": "PTM ds", "modality": "ptm", "matrix_file": "matrix.csv"}]
        data.pop("accessions", None)
        with pytest.raises(ValidationError, match="PRIDE"):
            StudyManifest.model_validate(data)

    def test_ptm_accession_satisfied(self):
        data = _base_manifest()
        data["datasets"] = [{"name": "PTM ds", "modality": "ptm", "matrix_file": "matrix.csv"}]
        data["accessions"] = {"pride": "PXD000001"}
        m = StudyManifest.model_validate(data)
        assert m.accessions.pride == "PXD000001"

    def test_time_series_no_accession_required(self):
        data = _base_manifest()
        data["datasets"] = [
            {
                "name": "TS ds",
                "modality": "time_series",
                "matrix_file": "matrix.csv",
                "time_unit": "hours",
            }
        ]
        data.pop("accessions", None)
        m = StudyManifest.model_validate(data)
        assert m.datasets[0].modality == "time_series"

    def test_mixed_rna_ptm_requires_both_accessions(self):
        data = _base_manifest()
        data["file_resources"].append({"filename": "ptm.csv", "file_type": "text/csv"})
        data["datasets"] = [
            {"name": "RNA ds", "modality": "rna_seq", "matrix_file": "matrix.csv"},
            {"name": "PTM ds", "modality": "ptm", "matrix_file": "ptm.csv"},
        ]
        # Only GEO provided -> PTM check should fail
        data["accessions"] = {"geo": "GSE12345"}
        with pytest.raises(ValidationError, match="PRIDE"):
            StudyManifest.model_validate(data)

    def test_mixed_rna_ptm_all_accessions(self):
        data = _base_manifest()
        data["file_resources"].append({"filename": "ptm.csv", "file_type": "text/csv"})
        data["datasets"] = [
            {"name": "RNA ds", "modality": "rna_seq", "matrix_file": "matrix.csv"},
            {"name": "PTM ds", "modality": "ptm", "matrix_file": "ptm.csv"},
        ]
        data["accessions"] = {"geo": "GSE12345", "pride": "PXD000001"}
        m = StudyManifest.model_validate(data)
        assert len(m.datasets) == 2
