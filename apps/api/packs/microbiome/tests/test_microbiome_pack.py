"""Microbiome pack: tables, migrations, manifest rules, scales and example data."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

import manifest_schema
import models
import packkit
from packs.microbiome import PACK

TABLES = {"taxon_features"}
OTHER_PACK_TABLES = {
    "cpg_features",
    "lipid_features",
    "protein_groups",
    "cell_annotations",
    "metabolite_features",
    "genotype_calls",
    "region_features",
    "variant_features",
}

pytestmark = pytest.mark.skipif(
    "microbiome" not in {p.name for p in packkit.enabled()}, reason="microbiome pack is off"
)


def _manifest(accessions=None) -> dict:
    return {
        "study_name": "s",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "microbiome", "matrix_file": "m.csv"}],
        "ontology": {"ncbi_taxon_id": 9606},
        "accessions": accessions,
    }


def test_declares_its_modality():
    assert PACK.modalities["microbiome"].feature_type == "taxon"
    assert packkit.default_feature_type("microbiome") == "taxon"


def test_tables_join_the_metadata():
    assert set(PACK.tables()) == TABLES


async def test_migrations_add_only_its_tables(migrate):
    tables = await migrate([PACK])
    assert TABLES <= tables
    assert not OTHER_PACK_TABLES & tables


def test_manifest_requires_an_accession():
    with pytest.raises(ValidationError, match="microbiome datasets must provide"):
        manifest_schema.StudyManifest.model_validate(_manifest())
    manifest_schema.StudyManifest.model_validate(_manifest({"bioproject": "PRJEB1234"}))


def test_measurement_scales():
    assert packkit.measurement_scale("taxon_count") == "linear"
    assert packkit.measurement_scale("taxon_clr") == "log"


async def test_example_data(db_session):
    from packs.microbiome.seed import seed

    before = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    await seed(db_session)
    await db_session.commit()
    after = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    assert after == before + 1
    dataset_id = (
        (
            await db_session.execute(
                select(models.Dataset.id)
                .where(models.Dataset.modality == "microbiome")
                .order_by(models.Dataset.id.desc())
            )
        )
        .scalars()
        .first()
    )
    feature = (
        (
            await db_session.execute(
                select(models.Feature).where(models.Feature.dataset_id == dataset_id)
            )
        )
        .scalars()
        .first()
    )
    await db_session.refresh(feature, ["taxon"])
    assert feature.taxon is not None
