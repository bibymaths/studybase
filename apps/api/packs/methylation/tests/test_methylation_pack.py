"""DNA methylation pack: tables, migrations, manifest rules, scales and example data."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

import manifest_schema
import models
import packkit
from packs.methylation import PACK

TABLES = {"cpg_features"}
OTHER_PACK_TABLES = {
    "lipid_features",
    "protein_groups",
    "cell_annotations",
    "metabolite_features",
    "genotype_calls",
    "taxon_features",
    "region_features",
    "variant_features",
}

pytestmark = pytest.mark.skipif(
    "methylation" not in {p.name for p in packkit.enabled()}, reason="methylation pack is off"
)


def _manifest(accessions=None) -> dict:
    return {
        "study_name": "s",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "methylation", "matrix_file": "m.csv"}],
        "ontology": {"ncbi_taxon_id": 9606},
        "accessions": accessions,
    }


def test_declares_its_modality():
    assert PACK.modalities["methylation"].feature_type == "cpg_site"
    assert packkit.default_feature_type("methylation") == "cpg_site"


def test_tables_join_the_metadata():
    assert set(PACK.tables()) == TABLES


async def test_migrations_add_only_its_tables(migrate):
    tables = await migrate([PACK])
    assert TABLES <= tables
    assert not OTHER_PACK_TABLES & tables


def test_manifest_requires_an_accession():
    with pytest.raises(ValidationError, match="methylation datasets must provide"):
        manifest_schema.StudyManifest.model_validate(_manifest())
    manifest_schema.StudyManifest.model_validate(_manifest({"geo": "GSE40279"}))


def test_measurement_scales():
    assert packkit.measurement_scale("methylation_beta") == "linear"
    assert packkit.measurement_scale("methylation_m_value") == "log"


async def test_example_data(db_session):
    from packs.methylation.seed import seed

    before = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    await seed(db_session)
    await db_session.commit()
    after = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    assert after == before + 1
    dataset_id = (
        (
            await db_session.execute(
                select(models.Dataset.id)
                .where(models.Dataset.modality == "methylation")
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
    await db_session.refresh(feature, ["cpg"])
    assert feature.cpg is not None
