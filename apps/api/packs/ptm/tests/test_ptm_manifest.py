"""PTM manifest rules: PRIDE / ProteomeXchange; UniMod terms in the ontology."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import manifest_schema
import packkit

pytestmark = pytest.mark.skipif(
    "ptm" not in {p.name for p in packkit.enabled()}, reason="ptm pack is off"
)


def _manifest(accessions=None, ontology=None) -> dict:
    return {
        "study_name": "s",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "ptm", "matrix_file": "m.csv"}],
        "ontology": ontology or {"ncbi_taxon_id": 9606},
        "accessions": accessions,
    }


def test_ptm_needs_pride_or_proteome_exchange():
    with pytest.raises(ValidationError, match="PRIDE"):
        manifest_schema.StudyManifest.model_validate(_manifest())
    for acc in ({"pride": "PXD000001"}, {"proteome_exchange": "PXD000001"}):
        manifest_schema.StudyManifest.model_validate(_manifest(acc))


def test_unimod_terms_are_a_list():
    m = manifest_schema.StudyManifest.model_validate(
        _manifest({"pride": "PXD1"}, {"ncbi_taxon_id": 9606, "mod_unimod": ["UNIMOD:21"]})
    )
    assert m.ontology.mod_unimod == ["UNIMOD:21"]
