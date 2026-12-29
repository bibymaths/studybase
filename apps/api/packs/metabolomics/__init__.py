"""Metabolomics pack: metabolite abundances: metabolites as features, with HMDB/ChEBI/KEGG ids."""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, Modality, Pack

PACK = Pack(
    name="metabolomics",
    title="Metabolomics",
    description="Metabolite abundances: metabolites as features, with HMDB/ChEBI/KEGG ids.",
    modalities={"metabolomics": Modality(feature_type="metabolite")},
    feature_types=frozenset({"metabolite"}),
    models="packs.metabolomics.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.metabolomics.seed:seed",
    web_view="matrix",
    measurement_scales={
        "metabolite_intensity": "linear",
        "metabolite_concentration": "linear",
        "metabolite_log2_intensity": "log",
    },
    accession_types=(
        ACCESSIONS["metabolights"],
        ACCESSIONS["metabolomics_workbench"],
    ),
    accession_rules=(
        AccessionRule(
            modality="metabolomics",
            any_of=(
                "metabolights",
                "metabolomics_workbench",
            ),
            message=(
                "Studies with metabolomics datasets must provide a MetaboLights "
                "(MTBLS...) or Metabolomics Workbench (ST...) accession in 'accessions'"
            ),
        ),
    ),
)
