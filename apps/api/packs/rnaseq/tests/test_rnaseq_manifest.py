"""RNA-seq manifest rules: GEO and SRA accessions; rna_seq needs one."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import manifest_schema
import packkit

pytestmark = pytest.mark.skipif(
    "rnaseq" not in {p.name for p in packkit.enabled()}, reason="rnaseq pack is off"
)


def _manifest(accessions=None) -> dict:
    return {
        "study_name": "s",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "rna_seq", "matrix_file": "m.csv"}],
        "ontology": {"ncbi_taxon_id": 9606},
        "accessions": accessions,
    }


def test_rna_seq_needs_geo_or_sra():
    with pytest.raises(ValidationError, match="GEO"):
        manifest_schema.StudyManifest.model_validate(_manifest())
    for acc in ({"geo": "GSE1"}, {"sra": "SRP1"}):
        manifest_schema.StudyManifest.model_validate(_manifest(acc))


def test_accession_patterns():
    with pytest.raises(ValidationError):
        manifest_schema.StudyManifest.model_validate(_manifest({"geo": "GEO1"}))


def test_rule_is_off_without_the_pack():
    models = manifest_schema.build(packkit.select("ptm"))
    with pytest.raises(ValidationError, match="modality"):
        models.StudyManifest.model_validate(_manifest({"geo": "GSE1"}))
