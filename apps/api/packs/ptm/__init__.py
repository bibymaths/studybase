"""PTM pack: proteins, peptides and post-translational modification sites."""

from pathlib import Path

from packkit import Modality, Pack

PACK = Pack(
    name="ptm",
    title="Post-translational modifications",
    description="Proteomics with modification sites: proteins, peptides, PTM sites, intensities.",
    modalities={"ptm": Modality(feature_type="ptm_site")},
    feature_types=frozenset({"protein", "peptide", "ptm_site"}),
    models="packs.ptm.models",
    migrations=Path(__file__).parent / "migrations",
    web_view="matrix",
)
