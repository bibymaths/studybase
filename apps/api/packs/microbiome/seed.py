"""Example data for the Microbiome pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.microbiome.models import TaxonFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    taxa = [
        ("Bacteroides", 816),
        ("Faecalibacterium", 216851),
        ("Prevotella", 838),
        ("Bifidobacterium", 1678),
        ("Akkermansia", 239934),
        ("Escherichia", 561),
    ]
    dataset, features, samples = await seed_study(
        session,
        name="Example microbiome: gut 16S",
        description="Genus-level 16S rRNA counts in six stool samples.",
        modality="microbiome",
        feature_type="taxon",
        features=[(name, {}) for name, _ in taxa],
        samples=[(f"stool_{i + 1}", {}) for i in range(6)],
        value=lambda i, j: float(rng.randint(0, 5000)),
        measurement_type="taxon_count",
        ontology={"ncbi_taxon_id": 9606, "environment_envo": "ENVO:00002003"},
        accessions={"bioproject": "PRJEB1234"},
    )
    for feature, (name, taxid) in zip(features, taxa):
        session.add(TaxonFeature(feature_id=feature.id, ncbi_taxon_id=taxid, rank="genus"))
