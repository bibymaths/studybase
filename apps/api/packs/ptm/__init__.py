"""PTM pack: proteins, peptides and post-translational modification sites."""

from pathlib import Path

from packkit import AccessionRule, AccessionType, Modality, OntologyField, Pack

PACK = Pack(
    name="ptm",
    title="Post-translational modifications",
    description="Proteomics with modification sites: proteins, peptides, PTM sites, intensities.",
    modalities={"ptm": Modality(feature_type="ptm_site")},
    feature_types=frozenset({"protein", "peptide", "ptm_site"}),
    models="packs.ptm.models",
    migrations=Path(__file__).parent / "migrations",
    web_view="matrix",
    measurement_scales={
        "ptm": "linear",
        "ptm_intensity": "linear",
        "ptm_log2_ratio": "log",
    },
    ontology_fields=(
        OntologyField(
            "mod_unimod",
            kind="str_list",
            description="List of UniMod modification identifiers for PTM studies",
        ),
    ),
    accession_types=(
        AccessionType("pride", r"^PXD\d+$", "PRIDE archive accession, e.g. PXD000001"),
        AccessionType(
            "proteome_exchange", r"^PXD\d+$", "ProteomeXchange accession, e.g. PXD000001"
        ),
    ),
    accession_rules=(
        AccessionRule(
            modality="ptm",
            any_of=("pride", "proteome_exchange"),
            message=(
                "Studies with ptm datasets must provide a PRIDE or "
                "ProteomeXchange (PXD...) accession in 'accessions'"
            ),
        ),
    ),
)
