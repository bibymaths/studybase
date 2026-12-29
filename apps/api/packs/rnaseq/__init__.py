"""RNA-seq pack: gene and transcript features, expression values."""

from pathlib import Path

from packkit import AccessionRule, AccessionType, Modality, Pack

PACK = Pack(
    name="rnaseq",
    title="RNA-seq",
    description="Bulk RNA-seq: genes and transcripts as features, counts and TPM.",
    modalities={"rna_seq": Modality(feature_type="gene")},
    feature_types=frozenset({"gene", "transcript"}),
    models="packs.rnaseq.models",
    migrations=Path(__file__).parent / "migrations",
    web_view="matrix",
    measurement_scales={
        "rna_count": "linear",
        "rna_tpm": "linear",
        "rna_log2_cpm": "log",
        "rna_log2_fold_change": "log",
    },
    accession_types=(
        AccessionType("geo", r"^GSE\d+$", "NCBI GEO series accession, e.g. GSE12345"),
        AccessionType("sra", r"^SRP\d+$", "NCBI SRA project accession, e.g. SRP123456"),
    ),
    accession_rules=(
        AccessionRule(
            modality="rna_seq",
            any_of=("geo", "sra"),
            message=(
                "Studies with rna_seq datasets must provide a GEO (GSE...) "
                "or SRA (SRP...) accession in 'accessions'"
            ),
        ),
    ),
)
