"""Epigenomics (peaks) pack: tables, migrations, manifest rules, scales and example data."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

import manifest_schema
import models
import packkit
from packs.epigenomics import PACK

TABLES = {"region_features"}
OTHER_PACK_TABLES = {
    "cpg_features",
    "lipid_features",
    "protein_groups",
    "cell_annotations",
    "metabolite_features",
    "genotype_calls",
    "taxon_features",
    "variant_features",
}

pytestmark = pytest.mark.skipif(
    "epigenomics" not in {p.name for p in packkit.enabled()}, reason="epigenomics pack is off"
)


def _manifest(accessions=None) -> dict:
    return {
        "study_name": "s",
        "file_resources": [{"filename": "m.csv", "file_type": "text/csv"}],
        "datasets": [{"name": "d", "modality": "epigenomics", "matrix_file": "m.csv"}],
        "ontology": {"ncbi_taxon_id": 9606},
        "accessions": accessions,
    }


def test_declares_its_modality():
    assert PACK.modalities["epigenomics"].feature_type == "genomic_region"
    assert packkit.default_feature_type("epigenomics") == "genomic_region"


def test_tables_join_the_metadata():
    assert set(PACK.tables()) == TABLES


async def test_migrations_add_only_its_tables(migrate):
    tables = await migrate([PACK])
    assert TABLES <= tables
    assert not OTHER_PACK_TABLES & tables


def test_manifest_requires_an_accession():
    with pytest.raises(ValidationError, match="epigenomics datasets must provide"):
        manifest_schema.StudyManifest.model_validate(_manifest())
    manifest_schema.StudyManifest.model_validate(_manifest({"encode": "ENCSR000AAA"}))


def test_measurement_scales():
    assert packkit.measurement_scale("peak_signal") == "linear"
    assert packkit.measurement_scale("peak_log2_fold_enrichment") == "log"


async def test_example_data(db_session):
    from packs.epigenomics.seed import seed

    before = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    await seed(db_session)
    await db_session.commit()
    after = (await db_session.execute(select(func.count(models.Study.id)))).scalar_one()
    assert after == before + 1
    dataset_id = (
        (
            await db_session.execute(
                select(models.Dataset.id)
                .where(models.Dataset.modality == "epigenomics")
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
    await db_session.refresh(feature, ["region"])
    assert feature.region is not None
