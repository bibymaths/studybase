"""Single-cell RNA-seq pack.

Single-cell RNA-seq: cells as samples (with cell type and cluster), genes as features.
"""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, Modality, OntologyField, Pack

PACK = Pack(
    name="scrnaseq",
    title="Single-cell RNA-seq",
    description=(
        "Single-cell RNA-seq: cells as samples (with cell type and cluster), genes as features."
    ),
    modalities={"scrna_seq": Modality(feature_type="gene")},
    feature_types=frozenset({"gene"}),
    models="packs.scrnaseq.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.scrnaseq.seed:seed",
    web_view="matrix",
    measurement_scales={
        "scrna_count": "linear",
        "scrna_log1p_normalized": "log",
    },
    ontology_fields=(
        OntologyField(
            "cell_type_cl",
            pattern=r"CL:\d{7}",
            hint="CL:XXXXXXX (7 digits)",
            description="Cell Ontology term of the main cell type, format CL:XXXXXXX",
        ),
    ),
    accession_types=(
        ACCESSIONS["geo"],
        ACCESSIONS["sra"],
        ACCESSIONS["arrayexpress"],
    ),
    accession_rules=(
        AccessionRule(
            modality="scrna_seq",
            any_of=(
                "geo",
                "sra",
                "arrayexpress",
            ),
            message=(
                "Studies with scrna_seq datasets must provide a GEO (GSE...), SRA "
                "(SRP...) or ArrayExpress (E-XXXX-...) accession in 'accessions'"
            ),
        ),
    ),
)
