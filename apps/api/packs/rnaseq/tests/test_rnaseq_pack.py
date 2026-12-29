"""RNA-seq pack: genes and transcripts, expression values."""

from __future__ import annotations

import pytest

import packkit
from packs.rnaseq import PACK

TABLES = {"gene_features", "transcript_features", "expression_measurements"}

pytestmark = pytest.mark.skipif(
    "rnaseq" not in {p.name for p in packkit.enabled()}, reason="rnaseq pack is off"
)


def test_declares_its_modality_and_feature_types():
    assert PACK.modalities["rna_seq"].feature_type == "gene"
    assert {"gene", "transcript"} == set(PACK.feature_types)


def test_tables_join_the_metadata():
    assert set(PACK.tables()) == TABLES


async def test_migrations_add_its_tables(migrate):
    tables = await migrate([PACK])
    assert TABLES <= tables
    assert not {"proteins", "ptm_sites"} & tables


async def test_gene_details_hang_off_a_core_feature(db_session):
    import models
    from packs.rnaseq.models import GeneFeature

    study = models.Study(name="Rnaseq pack study")
    db_session.add(study)
    await db_session.flush()
    ds = models.Dataset(study_id=study.id, name="d", modality="rna_seq")
    db_session.add(ds)
    await db_session.flush()
    feature = models.Feature(dataset_id=ds.id, name="TP53", feature_type="gene", meta={})
    db_session.add(feature)
    await db_session.flush()
    db_session.add(GeneFeature(feature_id=feature.id, gene_symbol="TP53", chromosome="17"))
    await db_session.commit()
    await db_session.refresh(feature, ["gene"])
    assert feature.gene.gene_symbol == "TP53"


def test_ingest_uses_gene_features_for_rna_seq():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "scripts" / "ingest_study.py"
    spec = importlib.util.spec_from_file_location("_ingest", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._infer_feature_type("rna_seq") == "gene"
