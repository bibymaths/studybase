"""RNA-seq pack: gene and transcript features, expression values."""

from pathlib import Path

from packkit import Modality, Pack

PACK = Pack(
    name="rnaseq",
    title="RNA-seq",
    description="Bulk RNA-seq: genes and transcripts as features, counts and TPM.",
    modalities={"rna_seq": Modality(feature_type="gene")},
    feature_types=frozenset({"gene", "transcript"}),
    models="packs.rnaseq.models",
    migrations=Path(__file__).parent / "migrations",
    web_view="matrix",
)
