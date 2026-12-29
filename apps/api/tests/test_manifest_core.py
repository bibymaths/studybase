"""
The core manifest and the rules packs contribute (#40).

These tests use only the core (the "generic" modality), so they run with any
set of packs, including none.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

import manifest_schema
import packkit

API_DIR = Path(__file__).resolve().parents[1]


def _manifest(**overrides) -> dict:
    data = {
        "study_name": "Core Study",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "generic", "matrix_file": "m.csv"}],
        "ontology": {"ncbi_taxon_id": 9606},
    }
    data.update(overrides)
    return data


def test_generic_dataset_needs_no_pack():
    m = manifest_schema.StudyManifest.model_validate(_manifest())
    assert m.datasets[0].modality == "generic"
    assert packkit.default_feature_type("generic") == "custom"


def test_unknown_modality_names_the_known_ones():
    data = _manifest(datasets=[{"name": "d", "modality": "alignment", "matrix_file": "m.csv"}])
    with pytest.raises(ValidationError, match="generic"):
        manifest_schema.StudyManifest.model_validate(data)


def test_extra_ontology_and_accession_keys_are_kept():
    """Nothing in a manifest is silently dropped."""
    data = _manifest(
        ontology={"ncbi_taxon_id": 9606, "cell_type_cl": "CL:0000236"},
        accessions={"zenodo": "10.5281/zenodo.1"},
    )
    m = manifest_schema.StudyManifest.model_validate(data)
    assert m.ontology.model_dump()["cell_type_cl"] == "CL:0000236"
    assert m.accessions.model_dump()["zenodo"] == "10.5281/zenodo.1"


def test_core_ontology_fields_are_checked():
    with pytest.raises(ValidationError, match="tissue_bto"):
        manifest_schema.StudyManifest.model_validate(
            _manifest(ontology={"ncbi_taxon_id": 9606, "tissue_bto": "BTO:1"})
        )
    with pytest.raises(ValidationError, match="ncbi_taxon_id"):
        manifest_schema.StudyManifest.model_validate(_manifest(ontology={}))


def test_models_follow_the_packs_given():
    core = manifest_schema.build(packkit.select("none"))
    data = _manifest(datasets=[{"name": "d", "modality": "rna_seq", "matrix_file": "m.csv"}])
    with pytest.raises(ValidationError, match="modality"):
        core.StudyManifest.model_validate(data)


def test_json_schema_lists_modalities_and_fields():
    schema = manifest_schema.json_schema()
    text = json.dumps(schema)
    for modality in packkit.modalities():
        assert modality in text
    assert "ncbi_taxon_id" in text


async def test_schema_endpoint(client):
    resp = await client.get("/manifest/schema")
    assert resp.status_code == 200
    assert resp.json()["title"] == "StudyManifest"


def test_published_schema_file_is_current():
    proc = subprocess.run(
        [sys.executable, str(API_DIR / "scripts" / "dump_manifest_schema.py"), "--check"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_packs_may_share_an_identical_field():
    shared = packkit.AccessionType("geo", r"^GSE\d+$", "GEO series")
    a = packkit.Pack(name="a", title="A", accession_types=(shared,))
    b = packkit.Pack(name="b", title="B", accession_types=(shared,))
    models = manifest_schema.build([a, b])
    assert "geo" in models.RepositoryAccessions.model_fields


def test_packs_may_not_define_one_field_two_ways():
    a = packkit.Pack(name="a", title="A", accession_types=(packkit.AccessionType("x", r"^A\d+$"),))
    b = packkit.Pack(name="b", title="B", accession_types=(packkit.AccessionType("x", r"^B\d+$"),))
    with pytest.raises(ValueError, match="x"):
        manifest_schema.build([a, b])


def test_common_accession_types_are_shared():
    names = {"geo", "sra", "arrayexpress", "pride", "proteome_exchange", "bioproject"}
    assert names <= set(packkit.ACCESSIONS)
