"""Example data for the Epigenomics (peaks) pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.epigenomics.models import RegionFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    peaks = [
        ("chr8", 127735434, 127736231, "MYC"),
        ("chr17", 7687000, 7688500, "TP53"),
        ("chr12", 6534000, 6535200, "GAPDH"),
        ("chr7", 5530000, 5531100, "ACTB"),
        ("chr1", 155185000, 155186200, "MUC1"),
    ]
    dataset, features, samples = await seed_study(
        session,
        name="Example epigenomics: H3K27ac ChIP-seq",
        description="H3K27ac signal at five promoters, two conditions.",
        modality="epigenomics",
        feature_type="genomic_region",
        features=[(f"{c}:{s}-{e}", {}) for c, s, e, _ in peaks],
        samples=[(f"{t}_rep{i + 1}", {"treatment": t}) for t in ("dmso", "drug") for i in range(2)],
        value=lambda i, j: round(rng.uniform(1, 80), 2),
        measurement_type="peak_signal",
        ontology={"ncbi_taxon_id": 9606, "genome_assembly": "GRCh38"},
        accessions={"encode": "ENCSR000AAA"},
    )
    for feature, (c, s, e, gene) in zip(features, peaks):
        session.add(
            RegionFeature(
                feature_id=feature.id,
                chromosome=c,
                start=s,
                end=e,
                assay="chip_seq",
                target="H3K27ac",
                nearest_gene=gene,
            )
        )
