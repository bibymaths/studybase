"""Epigenomics (peaks) pack.

ChIP-seq, ATAC-seq and similar: genomic regions as features, signal per sample.
"""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, AccessionType, Modality, OntologyField, Pack

PACK = Pack(
    name="epigenomics",
    title="Epigenomics (peaks)",
    description="ChIP-seq, ATAC-seq and similar: genomic regions as features, signal per sample.",
    modalities={"epigenomics": Modality(feature_type="genomic_region")},
    feature_types=frozenset({"genomic_region"}),
    models="packs.epigenomics.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.epigenomics.seed:seed",
    web_view="matrix",
    measurement_scales={
        "peak_signal": "linear",
        "peak_count": "linear",
        "peak_log2_fold_enrichment": "log",
    },
    ontology_fields=(
        OntologyField(
            "genome_assembly",
            description="Reference genome the coordinates refer to, e.g. GRCh38",
        ),
    ),
    accession_types=(
        ACCESSIONS["geo"],
        ACCESSIONS["sra"],
        AccessionType("encode", r"^ENCSR[0-9A-Z]{6}$", "ENCODE experiment, e.g. ENCSR000AAA"),
    ),
    accession_rules=(
        AccessionRule(
            modality="epigenomics",
            any_of=(
                "geo",
                "sra",
                "encode",
            ),
            message=(
                "Studies with epigenomics datasets must provide a GEO (GSE...), SRA "
                "(SRP...) or ENCODE (ENCSR...) accession in 'accessions'"
            ),
        ),
    ),
)
