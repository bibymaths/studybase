"""RNA-seq pack: gene and transcript features, expression values."""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, Modality, Pack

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
    accession_types=(ACCESSIONS["geo"], ACCESSIONS["sra"]),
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
