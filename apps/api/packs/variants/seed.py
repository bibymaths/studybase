"""Example data for the Genomic variants pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.variants.models import GenotypeCall, VariantFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    variants = [
        ("17", 7675088, "C", "T", "rs28934578", "TP53", "missense_variant"),
        ("7", 55191822, "T", "G", "rs121434568", "EGFR", "missense_variant"),
        ("12", 25245350, "C", "A", "rs121913529", "KRAS", "missense_variant"),
        ("19", 44908822, "C", "T", "rs7412", "APOE", "missense_variant"),
    ]
    genotypes = ["0/0", "0/1", "1/1"]
    calls = {(i, j): rng.choice(genotypes) for i in range(len(variants)) for j in range(6)}
    dataset, features, samples = await seed_study(
        session,
        name="Example variants: tumour panel",
        description="Four hotspot variants genotyped in six samples (dosage 0-2).",
        modality="variants",
        feature_type="variant",
        features=[(f"{c}:{p}{r}>{a}", {}) for c, p, r, a, *_ in variants],
        samples=[(f"patient_{j + 1}", {}) for j in range(6)],
        value=lambda i, j: float(genotypes.index(calls[(i, j)])),
        measurement_type="variant_dosage",
        ontology={"ncbi_taxon_id": 9606, "genome_assembly": "GRCh38"},
        accessions={"ega": "EGAS00001000001"},
    )
    for i, (feature, (c, p, r, a, rs, gene, csq)) in enumerate(zip(features, variants)):
        session.add(
            VariantFeature(
                feature_id=feature.id,
                chromosome=c,
                position=p,
                ref=r,
                alt=a,
                rsid=rs,
                gene_symbol=gene,
                consequence=csq,
            )
        )
    await session.flush()
    for i, feature in enumerate(features):
        for j, sample in enumerate(samples):
            session.add(
                GenotypeCall(
                    sample_id=sample.id,
                    variant_feature_id=feature.id,
                    genotype=calls[(i, j)],
                    depth=rng.randint(10, 200),
                )
            )
