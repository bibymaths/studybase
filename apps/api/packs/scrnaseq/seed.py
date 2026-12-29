"""Example data for the Single-cell RNA-seq pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.scrnaseq.models import CellAnnotation


async def seed(session) -> None:
    rng = random.Random(4242)
    genes = ["CD3E", "CD19", "MS4A1", "LYZ", "NKG7", "GNLY", "CD14", "PPBP"]
    types = [("CL:0000084", "T cell"), ("CL:0000236", "B cell"), ("CL:0000576", "monocyte")]
    cells = [(f"AAAC{i:04d}-1", types[i % 3]) for i in range(9)]
    dataset, features, samples = await seed_study(
        session,
        name="Example scRNA-seq: blood immune cells",
        description="Nine peripheral blood cells, three cell types (counts).",
        modality="scrna_seq",
        feature_type="gene",
        features=[(g, {}) for g in genes],
        samples=[(barcode, {}) for barcode, _ in cells],
        value=lambda i, j: None if rng.random() < 0.6 else float(rng.randint(1, 30)),
        measurement_type="scrna_count",
        ontology={"ncbi_taxon_id": 9606, "tissue_bto": "BTO:0000089", "cell_type_cl": "CL:0000084"},
        accessions={"geo": "GSE100000"},
    )
    for sample, (barcode, (cl, label)) in zip(samples, cells):
        session.add(
            CellAnnotation(
                sample_id=sample.id,
                barcode=barcode,
                cell_type_cl=cl,
                cell_type_label=label,
                cluster=label.split()[0],
                n_genes=rng.randint(500, 3000),
                n_counts=rng.randint(1000, 20000),
                pct_mito=round(rng.uniform(1, 10), 2),
            )
        )
