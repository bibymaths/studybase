"""Example data for the Metabolomics pack (fixed random seed)."""

from __future__ import annotations

import random

from packs._seedkit import seed_study
from packs.metabolomics.models import MetaboliteFeature


async def seed(session) -> None:
    rng = random.Random(4242)
    mets = [
        ("Glucose", "HMDB0000122", "C6H12O6", 180.0634),
        ("Lactate", "HMDB0000190", "C3H6O3", 90.0317),
        ("Glutamine", "HMDB0000641", "C5H10N2O3", 146.0691),
        ("Citrate", "HMDB0000094", "C6H8O7", 192.0270),
        ("Alanine", "HMDB0000161", "C3H7NO2", 89.0477),
        ("Pyruvate", "HMDB0000243", "C3H4O3", 88.0160),
    ]
    dataset, features, samples = await seed_study(
        session,
        name="Example metabolomics: plasma after fasting",
        description="Targeted plasma metabolite concentrations, fed and fasted.",
        modality="metabolomics",
        feature_type="metabolite",
        features=[(n, {}) for n, *_ in mets],
        samples=[
            (f"plasma_{s}_{i + 1}", {"state": s}) for s in ("fed", "fasted") for i in range(3)
        ],
        value=lambda i, j: round(rng.uniform(5, 500), 2),
        measurement_type="metabolite_concentration",
        unit="umol/L",
        ontology={"ncbi_taxon_id": 9606, "tissue_bto": "BTO:0000131"},
        accessions={"metabolights": "MTBLS1"},
    )
    for feature, (_, hmdb, formula, mz) in zip(features, mets):
        session.add(MetaboliteFeature(feature_id=feature.id, hmdb_id=hmdb, formula=formula, mz=mz))
