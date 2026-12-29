"""Example data for the Lipidomics pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.lipidomics.models import LipidFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    lipids = [
        ("PC 34:1", "PC"),
        ("PE 38:4", "PE"),
        ("TG 52:2", "TG"),
        ("Cer 42:1", "Cer"),
        ("SM 34:1", "SM"),
        ("LPC 16:0", "LPC"),
    ]
    dataset, features, samples = await seed_study(
        session,
        name="Example lipidomics: liver lipid profile",
        description="Lipid species in mouse liver on chow and high-fat diet.",
        modality="lipidomics",
        feature_type="lipid",
        features=[(n, {}) for n, _ in lipids],
        samples=[(f"liver_{d}_{i + 1}", {"diet": d}) for d in ("chow", "hfd") for i in range(3)],
        value=lambda i, j: round(rng.uniform(1e4, 1e7), 1),
        measurement_type="lipid_intensity",
        ontology={"ncbi_taxon_id": 10090, "tissue_bto": "BTO:0000759"},
        accessions={"metabolomics_workbench": "ST000001"},
    )
    for feature, (shorthand, cls) in zip(features, lipids):
        session.add(LipidFeature(feature_id=feature.id, lipid_class=cls, shorthand=shorthand))
