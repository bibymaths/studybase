"""Microbiome pack: 16S and shotgun metagenomics: taxa as features, counts or relative abundance."""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, AccessionType, Modality, OntologyField, Pack

PACK = Pack(
    name="microbiome",
    title="Microbiome",
    description="16S and shotgun metagenomics: taxa as features, counts or relative abundance.",
    modalities={"microbiome": Modality(feature_type="taxon")},
    feature_types=frozenset({"taxon"}),
    models="packs.microbiome.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.microbiome.seed:seed",
    web_view="matrix",
    measurement_scales={
        "taxon_count": "linear",
        "taxon_relative_abundance": "linear",
        "taxon_clr": "log",
    },
    ontology_fields=(
        OntologyField(
            "environment_envo",
            pattern=r"ENVO:\d{8}",
            hint="ENVO:XXXXXXXX (8 digits)",
            description="Environment Ontology term of the sampled environment",
        ),
    ),
    accession_types=(
        ACCESSIONS["sra"],
        ACCESSIONS["bioproject"],
        AccessionType("mgnify", r"^MGYS\d{8}$", "MGnify study, e.g. MGYS00000001"),
    ),
    accession_rules=(
        AccessionRule(
            modality="microbiome",
            any_of=(
                "sra",
                "bioproject",
                "mgnify",
            ),
            message=(
                "Studies with microbiome datasets must provide an SRA (SRP...), "
                "BioProject (PRJ...) or MGnify (MGYS...) accession in 'accessions'"
            ),
        ),
    ),
)
