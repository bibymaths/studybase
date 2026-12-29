"""Example data for the DNA methylation pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.methylation.models import CpgFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    probes = [
        ("cg00000029", "16", 53434200, "RBL2", "shore"),
        ("cg00000108", "3", 37459206, "C3orf35", "open_sea"),
        ("cg00000165", "1", 91194674, "BARHL2", "island"),
        ("cg00000236", "8", 42263294, "VDAC3", "island"),
        ("cg00000289", "14", 69341139, "ACTN1", "shore"),
    ]
    dataset, features, samples = await seed_study(
        session,
        name="Example methylation: blood age cohort",
        description="Beta values at five CpG probes in six blood samples.",
        modality="methylation",
        feature_type="cpg_site",
        features=[(p, {}) for p, *_ in probes],
        samples=[(f"blood_{i + 1}", {"age": 20 + 10 * i}) for i in range(6)],
        value=lambda i, j: None if (i, j) == (2, 4) else round(rng.uniform(0.02, 0.98), 4),
        measurement_type="methylation_beta",
        ontology={"ncbi_taxon_id": 9606, "tissue_bto": "BTO:0000089", "genome_assembly": "GRCh37"},
        accessions={"geo": "GSE40279"},
    )
    for feature, (p, c, pos, gene, rel) in zip(features, probes):
        session.add(
            CpgFeature(
                feature_id=feature.id,
                probe_id=p,
                chromosome=c,
                position=pos,
                gene_symbol=gene,
                island_relation=rel,
            )
        )
