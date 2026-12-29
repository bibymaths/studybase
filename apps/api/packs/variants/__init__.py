"""Genomic variants pack.

Genomic variants (VCF-like): variants as features, genotypes per sample.
"""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, AccessionType, Modality, OntologyField, Pack

PACK = Pack(
    name="variants",
    title="Genomic variants",
    description="Genomic variants (VCF-like): variants as features, genotypes per sample.",
    modalities={"variants": Modality(feature_type="variant")},
    feature_types=frozenset({"variant"}),
    models="packs.variants.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.variants.seed:seed",
    web_view="matrix",
    measurement_scales={
        "variant_dosage": "linear",
        "variant_allele_frequency": "linear",
    },
    ontology_fields=(
        OntologyField(
            "genome_assembly",
            description="Reference genome the coordinates refer to, e.g. GRCh38",
        ),
    ),
    accession_types=(
        ACCESSIONS["ega"],
        ACCESSIONS["bioproject"],
        ACCESSIONS["sra"],
        AccessionType("dbgap", r"^phs\d{6}(\.v\d+\.p\d+)?$", "dbGaP study, e.g. phs000001.v1.p1"),
    ),
    accession_rules=(
        AccessionRule(
            modality="variants",
            any_of=(
                "dbgap",
                "ega",
                "bioproject",
                "sra",
            ),
            message=(
                "Studies with variants datasets must provide a dbGaP (phs...), EGA "
                "(EGAS...), BioProject (PRJ...) or SRA (SRP...) accession in 'accessions'"
            ),
        ),
    ),
)
