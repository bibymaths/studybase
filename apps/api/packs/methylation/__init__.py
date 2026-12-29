"""DNA methylation pack: dNA methylation: CpG sites as features, beta or M values per sample."""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, Modality, OntologyField, Pack

PACK = Pack(
    name="methylation",
    title="DNA methylation",
    description="DNA methylation: CpG sites as features, beta or M values per sample.",
    modalities={"methylation": Modality(feature_type="cpg_site")},
    feature_types=frozenset({"cpg_site"}),
    models="packs.methylation.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.methylation.seed:seed",
    web_view="matrix",
    measurement_scales={
        "methylation_beta": "linear",
        "methylation_m_value": "log",
    },
    ontology_fields=(
        OntologyField(
            "genome_assembly",
            description="Reference genome the coordinates refer to, e.g. GRCh38",
        ),
    ),
    accession_types=(
        ACCESSIONS["geo"],
        ACCESSIONS["arrayexpress"],
        ACCESSIONS["ega"],
    ),
    accession_rules=(
        AccessionRule(
            modality="methylation",
            any_of=(
                "geo",
                "arrayexpress",
                "ega",
            ),
            message=(
                "Studies with methylation datasets must provide a GEO (GSE...), "
                "ArrayExpress (E-XXXX-...) or EGA (EGAS...) accession in 'accessions'"
            ),
        ),
    ),
)
