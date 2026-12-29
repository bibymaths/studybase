"""PTM pack: proteins, peptides, modification sites and their intensities."""

from __future__ import annotations

import pytest

import packkit
from packs.ptm import PACK

TABLES = {"proteins", "peptides", "ptm_sites", "ptm_measurements"}

pytestmark = pytest.mark.skipif(
    "ptm" not in {p.name for p in packkit.enabled()}, reason="ptm pack is off"
)


def test_declares_its_modality_and_feature_types():
    assert PACK.modalities["ptm"].feature_type == "ptm_site"
    assert {"protein", "peptide", "ptm_site"} == set(PACK.feature_types)


def test_tables_join_the_metadata():
    assert set(PACK.tables()) == TABLES


async def test_migrations_add_its_tables(migrate):
    tables = await migrate([PACK])
    assert TABLES <= tables
    assert not {"gene_features", "expression_measurements"} & tables


async def test_site_links_to_peptide_and_protein(db_session):
    import models
    from packs.ptm.models import Peptide, Protein, PtmMeasurement, PtmSite

    study = models.Study(name="Ptm pack study")
    db_session.add(study)
    await db_session.flush()
    ds = models.Dataset(study_id=study.id, name="d", modality="ptm")
    db_session.add(ds)
    await db_session.flush()
    prot_f, pep_f, site_f = (
        models.Feature(dataset_id=ds.id, name=n, feature_type=t, meta={})
        for n, t in (("P04637", "protein"), ("PEPTIDEK", "peptide"), ("S15", "ptm_site"))
    )
    sample = models.Sample(dataset_id=ds.id, name="s1", meta={})
    db_session.add_all([prot_f, pep_f, site_f, sample])
    await db_session.flush()
    db_session.add(Protein(feature_id=prot_f.id, accession="P04637"))
    await db_session.flush()
    db_session.add(Peptide(feature_id=pep_f.id, protein_feature_id=prot_f.id, sequence="PEPTIDEK"))
    await db_session.flush()
    db_session.add(
        PtmSite(
            feature_id=site_f.id,
            peptide_feature_id=pep_f.id,
            site_position=15,
            modification="Phospho",
        )
    )
    await db_session.flush()
    db_session.add(PtmMeasurement(sample_id=sample.id, ptm_feature_id=site_f.id, intensity=2.5))
    await db_session.commit()
    await db_session.refresh(site_f, ["ptm_site"])
    site = site_f.ptm_site
    await db_session.refresh(site, ["peptide", "measurements"])
    assert site.peptide.sequence == "PEPTIDEK"
    assert [m.intensity for m in site.measurements] == [2.5]
