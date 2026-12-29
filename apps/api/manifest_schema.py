"""
Pydantic v2 data contracts for study manifest validation.

A ``study_manifest.json`` file must conform to ``StudyManifest`` before any
data can be ingested.  The manifest has a core part (study, datasets, files,
publication, and open ``ontology`` and ``accessions`` maps) and rules that the
enabled packs contribute: ontology fields, accession types and patterns,
which accessions a modality requires, and per-dataset checks (see
``packkit.Pack``).  Keys a manifest gives beyond the known ones are kept, not
dropped.

``build(packs)`` makes the models for any set of packs; the module-level
names (``StudyManifest``, ``DatasetManifest``, ``OntologyTerms``,
``RepositoryAccessions``) are those for the enabled packs.
``json_schema()`` publishes the manifest as JSON Schema.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated, Any, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, create_model, model_validator

import packkit
from packkit import OntologyField

# ---------------------------------------------------------------------------
# File resources
# ---------------------------------------------------------------------------


class FileResource(BaseModel):
    """Tracks a physical file that is part of the study package."""

    filename: str = Field(..., description="Filename relative to the study directory")
    file_type: str = Field(..., description="MIME type or short descriptor, e.g. 'text/csv'")
    description: str | None = None
    checksum_md5: str | None = Field(
        None,
        pattern=r"^[a-fA-F0-9]{32}$",
        description="Optional MD5 hex digest for integrity checking",
    )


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

    title: str | None = None
    pmid: Annotated[str, Field(pattern=r"^\d{1,8}$")] | None = Field(
        None, description="PubMed ID: 1–8 digits"
    )
    doi: Annotated[str, Field(pattern=r"^10\.\d{4,9}/[^\s]+$")] | None = Field(
        None, description="Standard DOI format starting with '10.'"
    )
    journal: str | None = None
    year: int | None = Field(None, ge=1900, le=2100)


# ---------------------------------------------------------------------------
# Core ontology fields (every built-in pack uses them)
# ---------------------------------------------------------------------------

CORE_ONTOLOGY_FIELDS: tuple[OntologyField, ...] = (
    OntologyField(
        "tissue_bto",
        pattern=r"BTO:\d{7}",
        hint="BTO:XXXXXXX (7 digits)",
        description="BTO tissue term, format BTO:XXXXXXX (7 digits)",
    ),
    OntologyField(
        "disease_mondo",
        pattern=r"MONDO:\d{7}",
        hint="MONDO:XXXXXXX (7 digits)",
        description="MONDO disease term, format MONDO:XXXXXXX (7 digits)",
    ),
    OntologyField(
        "ncbi_taxon_id",
        kind="int",
        required=True,
        description="NCBI taxonomy integer identifier, e.g. 9606 for human",
    ),
)


def _pattern_check(field: OntologyField):
    def check(value):
        items = value if isinstance(value, list) else [value]
        for item in items:
            if item is not None and not re.fullmatch(field.pattern, item):
                raise ValueError(f"{field.name} must match {field.hint}, got '{item}'")
        return value

    return check


def _ontology_annotation(field: OntologyField):
    base: Any = {"str": str, "int": int, "str_list": list[str]}[field.kind]
    if field.pattern:
        base = Annotated[base, AfterValidator(_pattern_check(field))]
    if field.required:
        return (base, Field(..., description=field.description))
    return (base | None, Field(None, description=field.description))


# ---------------------------------------------------------------------------
# Model bases: the checks; build() adds the fields of the packs given
# ---------------------------------------------------------------------------


class _DatasetBase(BaseModel):
    """Describes a single dataset within the study."""

    _modalities: ClassVar[frozenset[str]] = frozenset()
    _rules: ClassVar[tuple[Any, ...]] = ()

    @model_validator(mode="after")
    def _check_modality_and_rules(self):
        allowed = type(self)._modalities
        if self.modality not in allowed:
            raise ValueError(
                f"modality must be one of: {', '.join(sorted(allowed))} "
                f"(set by the packs switched on); got '{self.modality}'"
            )
        for rule in type(self)._rules:
            rule(self)
        return self


class _StudyBase(BaseModel):
    """
    Root model for a study_manifest.json file.

    Validates all nested sub-models and enforces cross-model rules, such as
    the accessions each modality requires (contributed by the packs).
    """

    _accession_rules: ClassVar[tuple[packkit.AccessionRule, ...]] = ()

    @model_validator(mode="after")
    def _validate_matrix_files_declared(self):
        """Every matrix file referenced by a dataset must exist in file_resources."""
        declared = {f.filename for f in self.file_resources}
        for ds in self.datasets:
            _validate_matrix_file_exists(ds, declared)
        return self

    @model_validator(mode="after")
    def _cross_validate_accessions(self):
        """Each modality present must have one of the accessions its pack requires."""
        modalities = {ds.modality for ds in self.datasets}
        acc = self.accessions
        for rule in type(self)._accession_rules:
            if rule.modality not in modalities:
                continue
            if acc is None or not any(getattr(acc, name, None) for name in rule.any_of):
                raise ValueError(rule.message)
        return self


def _merge(kind: str, items: list[tuple[str, Any]]) -> list[Any]:
    """Fields in first-seen order; two packs may share one only if it is identical."""
    seen: dict[str, tuple[str, Any]] = {}
    for owner, item in items:
        if item.name in seen and seen[item.name][1] != item:
            raise ValueError(
                f"{kind} '{item.name}' is defined differently by {seen[item.name][0]} "
                f"and {owner}; use one definition (see packkit.ACCESSIONS)"
            )
        seen.setdefault(item.name, (owner, item))
    return [item for _, item in seen.values()]


@dataclass(frozen=True)
class ManifestModels:
    StudyManifest: type[BaseModel]
    DatasetManifest: type[BaseModel]
    OntologyTerms: type[BaseModel]
    RepositoryAccessions: type[BaseModel]


def build(packs: list[packkit.Pack]) -> ManifestModels:
    """The manifest models for the core and ``packs``."""
    open_map = ConfigDict(extra="allow")

    ontology_fields = _merge(
        "ontology field",
        [("core", f) for f in CORE_ONTOLOGY_FIELDS]
        + [(p.name, f) for p in packs for f in p.ontology_fields],
    )
    ontology = create_model(
        "OntologyTerms",
        __config__=open_map,
        __doc__="Controlled vocabulary and biological taxonomy for the study.",
        __module__=__name__,
        **{f.name: _ontology_annotation(f) for f in ontology_fields},
    )

    accession_fields: dict[str, Any] = {}
    for a in _merge("accession type", [(p.name, a) for p in packs for a in p.accession_types]):
        accession_fields[a.name] = (
            Annotated[str, Field(pattern=a.pattern)] | None,
            Field(None, description=a.description),
        )
    accessions = create_model(
        "RepositoryAccessions",
        __config__=open_map,
        __doc__="External repository identifiers for the study's raw data.",
        __module__=__name__,
        **accession_fields,
    )

    dataset = create_model(
        "DatasetManifest",
        __base__=_DatasetBase,
        __module__=__name__,
        name=(str, ...),
        description=(str | None, None),
        modality=(
            str,
            Field(
                ...,
                description="A modality of the core or of a pack switched on",
                json_schema_extra={"enum": sorted(packkit.modalities(packs))},
            ),
        ),
        time_unit=(
            str | None,
            Field(
                None, description="Required when modality is 'time_series' (e.g. 'hours', 'days')"
            ),
        ),
        matrix_file=(
            str,
            Field(..., description="Filename of the expression/intensity matrix CSV"),
        ),
        sample_metadata_file=(
            str | None,
            Field(None, description="Optional filename of sample metadata CSV"),
        ),
    )
    dataset._modalities = frozenset(packkit.modalities(packs))
    dataset._rules = tuple(rule for pack in packs for rule in pack.dataset_rules)

    study = create_model(
        "StudyManifest",
        __base__=_StudyBase,
        __module__=__name__,
        study_name=(str, ...),
        description=(str | None, None),
        file_resources=(
            list[FileResource],
            Field(..., min_length=1, description="All physical files associated with this study"),
        ),
        datasets=(
            list[dataset],
            Field(..., min_length=1, description="One or more datasets in the study"),
        ),
        publication=(PublicationMeta | None, None),
        ontology=(ontology, ...),
        accessions=(accessions | None, None),
    )
    study._accession_rules = tuple(rule for pack in packs for rule in pack.accession_rules)
    return ManifestModels(study, dataset, ontology, accessions)


def json_schema(packs: list[packkit.Pack] | None = None) -> dict[str, Any]:
    """The manifest as JSON Schema, for the given packs (default: the enabled ones)."""
    models = build(packkit.enabled() if packs is None else packs)
    schema = models.StudyManifest.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return schema


_enabled = build(packkit.enabled())
StudyManifest = _enabled.StudyManifest
DatasetManifest = _enabled.DatasetManifest
OntologyTerms = _enabled.OntologyTerms
RepositoryAccessions = _enabled.RepositoryAccessions
