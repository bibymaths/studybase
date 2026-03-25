"""
Pydantic v2 data contracts for study manifest validation.

A ``study_manifest.json`` file must conform to the ``StudyManifest``
model defined here before any data can be ingested. All nested models
enforce strict ontology formatting, cross-validated accession numbers,
and modality-aware business rules.
"""
from __future__ import annotations

import re
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# File resources
# ---------------------------------------------------------------------------

class FileResource(BaseModel):
    """Tracks a physical file that is part of the study package."""

    filename: str = Field(..., description="Filename relative to the study directory")
    file_type: str = Field(..., description="MIME type or short descriptor, e.g. 'text/csv'")
    description: Optional[str] = None
    checksum_md5: Optional[str] = Field(
        None,
        pattern=r"^[a-fA-F0-9]{32}$",
        description="Optional MD5 hex digest for integrity checking",
    )


# ---------------------------------------------------------------------------
# Dataset manifest
# ---------------------------------------------------------------------------

class DatasetManifest(BaseModel):
    """Describes a single dataset within the study."""

    name: str
    description: Optional[str] = None
    modality: Literal["rna_seq", "ptm", "time_series"]
    time_unit: Optional[str] = Field(
        None,
        description="Required when modality is 'time_series' (e.g. 'hours', 'days')",
    )
    matrix_file: str = Field(..., description="Filename of the expression/intensity matrix CSV")
    sample_metadata_file: Optional[str] = Field(
        None,
        description="Optional filename of sample metadata CSV",
    )

    @model_validator(mode="after")
    def _require_time_unit_for_time_series(self) -> "DatasetManifest":
        if self.modality == "time_series" and not self.time_unit:
            raise ValueError(
                "time_unit is required when modality is 'time_series'"
            )
        return self


def _validate_matrix_file_exists(
    dataset: DatasetManifest,
    declared_files: set[str],
) -> None:
    """Raise ValueError if the dataset's matrix file is not in declared_files."""
    if dataset.matrix_file not in declared_files:
        raise ValueError(
            f"Dataset '{dataset.name}': matrix_file '{dataset.matrix_file}' "
            f"is not listed in the study's file_resources"
        )
    if dataset.sample_metadata_file and dataset.sample_metadata_file not in declared_files:
        raise ValueError(
            f"Dataset '{dataset.name}': sample_metadata_file "
            f"'{dataset.sample_metadata_file}' is not listed in the study's "
            f"file_resources"
        )


# ---------------------------------------------------------------------------
# Publication metadata
# ---------------------------------------------------------------------------

class PublicationMeta(BaseModel):
    """Bibliographic metadata for a study publication."""

    title: Optional[str] = None
    pmid: Optional[Annotated[str, Field(pattern=r"^\d{1,8}$")]] = Field(
        None, description="PubMed ID: 1–8 digits"
    )
    doi: Optional[Annotated[str, Field(pattern=r"^10\.\d{4,9}/[^\s]+$")]] = Field(
        None, description="Standard DOI format starting with '10.'"
    )
    journal: Optional[str] = None
    year: Optional[int] = Field(None, ge=1900, le=2100)


# ---------------------------------------------------------------------------
# Ontology terms
# ---------------------------------------------------------------------------

class OntologyTerms(BaseModel):
    """Controlled vocabulary and biological taxonomy for the study."""

    tissue_bto: Optional[str] = Field(
        None,
        description="BTO tissue term, format BTO:XXXXXXX (7 digits)",
    )
    disease_mondo: Optional[str] = Field(
        None,
        description="MONDO disease term, format MONDO:XXXXXXX (7 digits)",
    )
    ncbi_taxon_id: int = Field(..., description="NCBI taxonomy integer identifier, e.g. 9606 for human")
    mod_unimod: Optional[List[str]] = Field(
        None,
        description="List of UniMod modification identifiers for PTM studies",
    )

    @field_validator("tissue_bto")
    @classmethod
    def _validate_bto(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.fullmatch(r"BTO:\d{7}", v):
            raise ValueError(f"tissue_bto must match BTO:XXXXXXX (7 digits), got '{v}'")
        return v

    @field_validator("disease_mondo")
    @classmethod
    def _validate_mondo(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.fullmatch(r"MONDO:\d{7}", v):
            raise ValueError(f"disease_mondo must match MONDO:XXXXXXX (7 digits), got '{v}'")
        return v


# ---------------------------------------------------------------------------
# Repository accessions
# ---------------------------------------------------------------------------

class RepositoryAccessions(BaseModel):
    """External repository identifiers for the study's raw data."""

    geo: Optional[Annotated[str, Field(pattern=r"^GSE\d+$")]] = Field(
        None, description="NCBI GEO series accession, e.g. GSE12345"
    )
    sra: Optional[Annotated[str, Field(pattern=r"^SRP\d+$")]] = Field(
        None, description="NCBI SRA project accession, e.g. SRP123456"
    )
    pride: Optional[Annotated[str, Field(pattern=r"^PXD\d+$")]] = Field(
        None, description="PRIDE archive accession, e.g. PXD000001"
    )
    proteome_exchange: Optional[Annotated[str, Field(pattern=r"^PXD\d+$")]] = Field(
        None, description="ProteomeXchange accession, e.g. PXD000001"
    )


# ---------------------------------------------------------------------------
# Top-level study manifest
# ---------------------------------------------------------------------------

class StudyManifest(BaseModel):
    """
    Root model for a study_manifest.json file.

    Validates all nested sub-models and enforces cross-model business rules
    such as GEO/SRA requirements for RNA-seq datasets and PRIDE requirements
    for PTM datasets.
    """

    study_name: str
    description: Optional[str] = None
    file_resources: List[FileResource] = Field(
        ..., min_length=1, description="All physical files associated with this study"
    )
    datasets: List[DatasetManifest] = Field(
        ..., min_length=1, description="One or more datasets in the study"
    )
    publication: Optional[PublicationMeta] = None
    ontology: OntologyTerms
    accessions: Optional[RepositoryAccessions] = None

    @model_validator(mode="after")
    def _validate_matrix_files_declared(self) -> "StudyManifest":
        """Every matrix file referenced by a dataset must exist in file_resources."""
        declared = {f.filename for f in self.file_resources}
        for ds in self.datasets:
            _validate_matrix_file_exists(ds, declared)
        return self

    @model_validator(mode="after")
    def _cross_validate_accessions(self) -> "StudyManifest":
        """
        Enforce repository accession requirements based on dataset modalities:
        - rna_seq datasets require at least one of GEO or SRA accession.
        - ptm datasets require at least one of PRIDE or ProteomeXchange accession.
        """
        modalities = {ds.modality for ds in self.datasets}
        acc = self.accessions

        if "rna_seq" in modalities:
            has_geo_or_sra = acc is not None and (acc.geo or acc.sra)
            if not has_geo_or_sra:
                raise ValueError(
                    "Studies with rna_seq datasets must provide a GEO (GSE...) "
                    "or SRA (SRP...) accession in 'accessions'"
                )

        if "ptm" in modalities:
            has_pride_or_px = acc is not None and (acc.pride or acc.proteome_exchange)
            if not has_pride_or_px:
                raise ValueError(
                    "Studies with ptm datasets must provide a PRIDE or "
                    "ProteomeXchange (PXD...) accession in 'accessions'"
                )

        return self
