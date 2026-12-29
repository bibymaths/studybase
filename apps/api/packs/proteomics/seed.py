"""Example data for the Proteomics pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.proteomics.models import ProteinGroup


async def seed(session) -> None:
    rng = random.Random(4242)
    genes = ["TP53", "EGFR", "MYC", "GAPDH", "ACTB", "VIM", "ALB", "KRT18"]
    uniprot = ["P04637", "P00533", "P01106", "P04406", "P60709", "P08670", "P02768", "P05783"]
    dataset, features, samples = await seed_study(
        session,
        name="Example proteomics: cancer cell lines (LFQ)",
        description="Label-free protein quantification across six cell lines.",
        modality="proteomics",
        feature_type="protein_group",
        features=[(g, {"uniprot": u}) for g, u in zip(genes, uniprot)],
        samples=[(f"line_{i + 1}", {"cell_line": f"line_{i + 1}"}) for i in range(6)],
        value=lambda i, j: None if (i + j) % 11 == 0 else round(rng.uniform(1e5, 1e8), 1),
        measurement_type="protein_lfq",
        ontology={"ncbi_taxon_id": 9606},
        accessions={"pride": "PXD000001"},
    )
    for feature, u in zip(features, uniprot):
        session.add(
            ProteinGroup(
                feature_id=feature.id,
                accessions=[u],
                gene_names=feature.name,
                n_peptides=rng.randint(2, 40),
                quantification="LFQ",
            )
        )
