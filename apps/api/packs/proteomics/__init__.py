"""Proteomics pack: protein abundance (label-free, TMT/iTRAQ): protein groups as features."""

from pathlib import Path

from packkit import ACCESSIONS, AccessionRule, AccessionType, Modality, Pack

PACK = Pack(
    name="proteomics",
    title="Proteomics",
    description="Protein abundance (label-free, TMT/iTRAQ): protein groups as features.",
    modalities={"proteomics": Modality(feature_type="protein_group")},
    feature_types=frozenset({"protein_group"}),
    models="packs.proteomics.models",
    migrations=Path(__file__).parent / "migrations",
    seed="packs.proteomics.seed:seed",
    web_view="matrix",
    measurement_scales={
        "protein_intensity": "linear",
        "protein_lfq": "linear",
        "protein_log2_intensity": "log",
        "protein_tmt_log2_ratio": "log",
    },
    accession_types=(
        ACCESSIONS["pride"],
        ACCESSIONS["proteome_exchange"],
        AccessionType("massive", r"^MSV\d{9}$", "MassIVE dataset, e.g. MSV000080000"),
        AccessionType("jpost", r"^JPST\d{6}$", "jPOST repository, e.g. JPST000001"),
    ),
    accession_rules=(
        AccessionRule(
            modality="proteomics",
            any_of=(
                "pride",
                "proteome_exchange",
                "massive",
                "jpost",
            ),
            message=(
                "Studies with proteomics datasets must provide a PRIDE, "
                "ProteomeXchange (PXD...), MassIVE (MSV...) or jPOST (JPST...) "
                "accession in 'accessions'"
            ),
        ),
    ),
)
