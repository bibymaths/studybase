"""Lipidomics pack.

Lipid species abundances: lipids as features, with LIPID MAPS / SwissLipids ids.
"""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, Modality, Pack

PACK = Pack(
    name="lipidomics",
    title="Lipidomics",
    description="Lipid species abundances: lipids as features, with LIPID MAPS / SwissLipids ids.",
    modalities={"lipidomics": Modality(feature_type="lipid")},
    feature_types=frozenset({"lipid"}),
    models="packs.lipidomics.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.lipidomics.seed:seed",
    web_view="matrix",
    measurement_scales={
        "lipid_intensity": "linear",
        "lipid_concentration": "linear",
        "lipid_log2_intensity": "log",
    },
    accession_types=(
        ACCESSIONS["metabolights"],
        ACCESSIONS["metabolomics_workbench"],
    ),
    accession_rules=(
        AccessionRule(
            modality="lipidomics",
            any_of=(
                "metabolights",
                "metabolomics_workbench",
            ),
            message=(
                "Studies with lipidomics datasets must provide a MetaboLights "
                "(MTBLS...) or Metabolomics Workbench (ST...) accession in 'accessions'"
            ),
        ),
    ),
)
