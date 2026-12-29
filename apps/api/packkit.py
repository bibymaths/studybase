"""
Data-type packs.

The core of the catalogue knows studies, datasets, timepoints, samples,
features, measurements and files.  A *pack* adds a data type:

* ``modalities``: the dataset modalities it owns, each with the feature type
  that ingest uses by default (``rna_seq`` -> ``gene``);
* ``feature_types``: the feature types it adds;
* ``models``: a module that defines its tables on ``database.Base``;
* ``migrations``: a directory of Alembic migrations for those tables, on a
  branch of its own that depends on the core baseline;
* ``router``: an optional ``module:attribute`` with an ``APIRouter``;
* ``web_view``: an optional name of a view the web app renders for it;
* ``seed``: an optional ``module:function`` (``async def seed(session)``)
  that inserts example data;
* manifest rules: ``ontology_fields`` it adds to the manifest's ontology map,
  ``accession_types`` (repository identifiers and their patterns),
  ``accession_rules`` (which accessions a modality requires) and
  ``dataset_rules`` (checks on each dataset of its modalities).

Packs are found in the ``packs`` directory (the built-in ones) and in the
``studybase.packs`` entry-point group (installed packages).  ``PACKS`` in
.env chooses which are switched on: ``all`` (default), ``none``, or a
comma-separated list of names.  See docs/packs.md.
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from functools import cache
from importlib import metadata
from pathlib import Path
from typing import Any

ENTRY_POINT_GROUP = "studybase.packs"
PACKS_DIR = Path(__file__).resolve().parent / "packs"

#: Feature type the core always accepts.
CORE_FEATURE_TYPES = frozenset({"custom"})


@dataclass(frozen=True)
class OntologyField:
    """A key of the manifest's ``ontology`` map, checked when present.

    ``kind`` is ``"str"``, ``"int"`` or ``"str_list"``; ``pattern`` applies to
    strings (each item of a list); ``hint`` describes the format in errors.
    """

    name: str
    kind: str = "str"
    pattern: str | None = None
    hint: str = ""
    required: bool = False
    description: str = ""


@dataclass(frozen=True)
class AccessionType:
    """A key of the manifest's ``accessions`` map: a repository identifier."""

    name: str
    pattern: str
    description: str = ""


#: Repository accessions several packs use.  Packs reuse these objects, so a
#: key always has one pattern; the manifest refuses two different definitions.
ACCESSIONS: dict[str, AccessionType] = {
    a.name: a
    for a in (
        AccessionType("geo", r"^GSE\d+$", "NCBI GEO series accession, e.g. GSE12345"),
        AccessionType("sra", r"^SRP\d+$", "NCBI SRA project accession, e.g. SRP123456"),
        AccessionType(
            "arrayexpress", r"^E-[A-Z]{4}-\d+$", "ArrayExpress / BioStudies, e.g. E-MTAB-1234"
        ),
        AccessionType(
            "bioproject", r"^PRJ(NA|EB|DB)\d+$", "BioProject (NCBI, ENA, DDBJ), e.g. PRJNA12345"
        ),
        AccessionType("pride", r"^PXD\d+$", "PRIDE archive accession, e.g. PXD000001"),
        AccessionType(
            "proteome_exchange", r"^PXD\d+$", "ProteomeXchange accession, e.g. PXD000001"
        ),
        AccessionType(
            "ega", r"^EGAS\d{11}$", "European Genome-phenome Archive study, e.g. EGAS00001000001"
        ),
        AccessionType("metabolights", r"^MTBLS\d+$", "MetaboLights study accession, e.g. MTBLS1"),
        AccessionType(
            "metabolomics_workbench", r"^ST\d{6}$", "Metabolomics Workbench study, e.g. ST000001"
        ),
    )
}


@dataclass(frozen=True)
class AccessionRule:
    """Studies with a dataset of ``modality`` must give one of ``any_of``."""

    modality: str
    any_of: tuple[str, ...]
    message: str


@dataclass(frozen=True)
class Modality:
    """A dataset modality and the feature type ingest uses for it by default."""

    feature_type: str


@dataclass(frozen=True)
class Pack:
    name: str
    title: str
    modalities: dict[str, Modality] = field(default_factory=dict)
    feature_types: frozenset[str] = frozenset()
    models: str | None = None
    migrations: Path | None = None
    router: str | None = None
    web_view: str | None = None
    seed: str | None = None
    description: str = ""
    ontology_fields: tuple[OntologyField, ...] = ()
    accession_types: tuple[AccessionType, ...] = ()
    accession_rules: tuple[AccessionRule, ...] = ()
    #: Callables ``(dataset_manifest) -> None`` that raise ValueError.
    dataset_rules: tuple[Any, ...] = ()
    #: Scale of each measurement type it defines: "linear" or "log".  Sets how
    #: trajectories are normalized (ratio or difference to the baseline).
    measurement_scales: dict[str, str] = field(default_factory=dict)

    def tables(self) -> list[str]:
        """Names of the tables this pack defines (imports its models)."""
        if not self.models:
            return []
        module = importlib.import_module(self.models)
        return sorted(
            obj.__table__.name
            for obj in vars(module).values()
            if isinstance(obj, type)
            and obj.__module__ == module.__name__
            and hasattr(obj, "__table__")
        )

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "modalities": {k: {"feature_type": v.feature_type} for k, v in self.modalities.items()},
            "feature_types": sorted(self.feature_types),
            "tables": self.tables(),
            "router": self.router is not None,
            "web_view": self.web_view,
            "ontology_fields": [f.name for f in self.ontology_fields],
            "accession_types": [a.name for a in self.accession_types],
        }




def _resolve(ref: str):
    module, _, attr = ref.partition(":")
    obj = importlib.import_module(module)
    return getattr(obj, attr) if attr else obj


#: Modality the core always accepts: datasets of ``custom`` features, no rules.
CORE_MODALITIES = {"generic": Modality(feature_type="custom")}


@cache
def available_packs() -> dict[str, Pack]:
    """Every pack that can be switched on, by name."""
    found: dict[str, Pack] = {}
    for info in pkgutil.iter_modules([str(PACKS_DIR)]):
        if info.ispkg:
            pack = importlib.import_module(f"packs.{info.name}").PACK
            found[pack.name] = pack
    for ep in metadata.entry_points(group=ENTRY_POINT_GROUP):
        pack = ep.load()
        if pack.name in found:
            raise ValueError(f"pack {pack.name!r} is defined twice ({ep.value})")
        found[pack.name] = pack
    return found


def select(setting: str) -> list[Pack]:
    """The packs a PACKS setting names, in a stable order."""
    known = available_packs()
    value = (setting or "").strip().lower()
    if value in {"", "none"}:
        return []
    if value == "all":
        return [known[name] for name in sorted(known)]
    names = [n.strip() for n in value.split(",") if n.strip()]
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError(
            f"unknown pack(s) in PACKS: {', '.join(unknown)}; available: {', '.join(sorted(known))}"
        )
    return [known[name] for name in sorted(set(names))]


def enabled() -> list[Pack]:
    """The packs switched on by the PACKS setting."""
    from config import get_settings

    return select(get_settings().packs)


def default_feature_type(modality: str, packs: list[Pack] | None = None) -> str | None:
    if modality in CORE_MODALITIES:
        return CORE_MODALITIES[modality].feature_type
    for pack in enabled() if packs is None else packs:
        if modality in pack.modalities:
            return pack.modalities[modality].feature_type
    return None


def modalities(packs: list[Pack] | None = None) -> set[str]:
    """The core modality and those of ``packs`` (default: the enabled ones)."""
    return set(CORE_MODALITIES) | {
        m for p in (enabled() if packs is None else packs) for m in p.modalities
    }


def feature_types(packs: list[Pack] | None = None) -> set[str]:
    types = set(CORE_FEATURE_TYPES)
    for pack in enabled() if packs is None else packs:
        types |= pack.feature_types
    return types


_loaded = False


def load_models() -> None:
    """Import the models of the enabled packs, so their tables join the metadata."""
    global _loaded
    if _loaded:
        return
    _loaded = True

    for pack in enabled():
        if not pack.models:
            continue
        importlib.import_module(pack.models)


def measurement_scale(measurement_type: str | None, packs: list[Pack] | None = None) -> str | None:
    """The scale ("linear" or "log") a pack declares for ``measurement_type``."""
    if measurement_type is None:
        return None
    for pack in enabled() if packs is None else packs:
        if measurement_type in pack.measurement_scales:
            return pack.measurement_scales[measurement_type]
    return None


def migration_dirs() -> list[Path]:
    return [p.migrations for p in enabled() if p.migrations is not None]


def routers() -> list[Any]:
    return [_resolve(p.router) for p in enabled() if p.router]


def seeders() -> list[tuple[str, Any]]:
    return [(p.name, _resolve(p.seed)) for p in enabled() if p.seed]
