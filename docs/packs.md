# Data-type packs

The core of the catalogue is general: **studies → datasets → timepoints,
samples, features, measurements and files**, with provenance, annotations,
versions, QC, curation, audit, search and export. Anything specific to one kind
of data comes from a **pack**.

11 packs are built in, and all are switched on by default:

| Pack | Modality | Default feature type | Feature types | Tables |
|---|---|---|---|---|
| `epigenomics` | `epigenomics` | `genomic_region` | `genomic_region` | `region_features` |
| `lipidomics` | `lipidomics` | `lipid` | `lipid` | `lipid_features` |
| `metabolomics` | `metabolomics` | `metabolite` | `metabolite` | `metabolite_features` |
| `methylation` | `methylation` | `cpg_site` | `cpg_site` | `cpg_features` |
| `microbiome` | `microbiome` | `taxon` | `taxon` | `taxon_features` |
| `proteomics` | `proteomics` | `protein_group` | `protein_group` | `protein_groups` |
| `ptm` | `ptm` | `ptm_site` | `peptide`, `protein`, `ptm_site` | `peptides`, `proteins`, `ptm_measurements`, `ptm_sites` |
| `rnaseq` | `rna_seq` | `gene` | `gene`, `transcript` | `expression_measurements`, `gene_features`, `transcript_features` |
| `scrnaseq` | `scrna_seq` | `gene` | `gene` | `cell_annotations` |
| `timeseries` | `time_series` | `custom` | (any) | none: it uses the core `timepoints` |
| `variants` | `variants` | `variant` | `variant` | `genotype_calls`, `variant_features` |

The core itself always accepts the modality `generic` and the feature type
`custom`. Each pack's manifest rules, accession types and value scales are
listed in the [ingestion guide](data-ingestion.md#modality-specific-requirements).

## Switching packs on and off

`PACKS` in `apps/api/.env` (or the environment):

```bash
PACKS=all                 # default: every available pack
PACKS=rnaseq,timeseries   # only these
PACKS=none                # the core alone
```

An unknown name stops the API at start-up, with the list of available packs.
`GET /packs` lists the packs that are switched on, with their modalities,
feature types, tables and web view.

Switching a pack **off** leaves its tables and data in the database; it only
stops migrating them and stops offering its routes. Switching it **on** again
continues where it left off.

## What a pack provides

A pack is a Python package with a `PACK` object (`packkit.Pack`):

| Field | What it is |
|---|---|
| `name` | Short name, used in `PACKS` and as its migration branch label |
| `title`, `description` | Shown by `GET /packs` |
| `modalities` | Dataset modalities it owns, each with the feature type ingest uses by default |
| `feature_types` | Feature types it adds |
| `models` | Module that defines its tables on `database.Base` |
| `migrations` | Directory with its Alembic migrations (its own branch) |
| `router` | Optional `"module:attribute"` of a FastAPI `APIRouter` |
| `web_view` | Optional name of the view the web app shows for its datasets |
| `seed` | Optional `"module:function"`: `async def seed(session)` inserting example data |
| `ontology_fields` | `OntologyField`s it adds to the manifest's `ontology` map (name, kind `str`/`int`/`str_list`, pattern, required) |
| `accession_types` | `AccessionType`s it adds to the manifest's `accessions` map (name and pattern) |
| `accession_rules` | `AccessionRule`s: a study with a dataset of this modality must give one of these accessions |
| `dataset_rules` | Callables `(dataset) -> None` that raise `ValueError`, run on every dataset |

Its tests go in `<pack>/tests/`; the core fixtures (`client`, `admin_client`,
`db_session`) and a `migrate` fixture are available there.

## Writing a pack: metabolomics

The example adds metabolite features with an identifier and a formula, and a
route that looks metabolites up by HMDB id.

### 1. The package

Built-in packs live in `apps/api/packs/<name>/`; a pack in its own
distribution registers through an entry point instead (see below).

```text
apps/api/packs/metabolomics/
├── __init__.py
├── models.py
├── router.py
├── migrations/
└── tests/
    ├── __init__.py
    └── test_metabolomics_pack.py
```

`__init__.py`:

```python
from pathlib import Path

from packkit import AccessionRule, AccessionType, Modality, Pack

PACK = Pack(
    name="metabolomics",
    title="Metabolomics",
    description="Metabolite abundances; metabolites as features.",
    modalities={"metabolomics": Modality(feature_type="metabolite")},
    feature_types=frozenset({"metabolite"}),
    models="packs.metabolomics.models",
    migrations=Path(__file__).parent / "migrations",
    router="packs.metabolomics.router:router",
    # Manifest rules: MetaboLights accessions, required for metabolomics datasets.
    accession_types=(
        AccessionType("metabolights", r"^MTBLS\d+$", "MetaboLights study, e.g. MTBLS1"),
    ),
    accession_rules=(
        AccessionRule(
            modality="metabolomics",
            any_of=("metabolights",),
            message="Studies with metabolomics datasets must provide a MetaboLights "
            "(MTBLS...) accession in 'accessions'",
        ),
    ),
)
```

The manifest then accepts `"modality": "metabolomics"` datasets, checks
`accessions.metabolights`, and `GET /manifest/schema` includes both. After
adding rules, regenerate the published schema:
`python scripts/dump_manifest_schema.py`.

### 2. Tables

`models.py`: a table that hangs off a core feature, like the RNA-seq and PTM
packs do. `backref` adds `feature.metabolite` to the core model without the
core knowing about the pack.

```python
from sqlalchemy import Column, ForeignKey, Text
from sqlalchemy.orm import backref, relationship

from coltypes import FK_TYPE
from database import Base


class MetaboliteFeature(Base):
    __tablename__ = "metabolite_features"

    feature_id = Column(FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    hmdb_id = Column(Text)
    formula = Column(Text)

    feature = relationship("Feature", backref=backref("metabolite", uselist=False))
```

### 3. Migrations

Switch the pack on, bring the database up to date (autogenerate compares the
models with it), then create the pack's first migration on a branch of its own
that depends on the current core head:

```bash
cd apps/api
export PACKS=all          # or a list that includes metabolomics
python db_migrate.py      # migrate the core and the other packs first
python db_migrate.py revision --autogenerate -m "metabolomics tables" \
    --head base --branch-label metabolomics \
    --version-path packs/metabolomics/migrations --depends-on core@head
```

Review the generated file: it must create only the pack's tables. Later
migrations of the pack go on its branch with `--head metabolomics@head`. Then
regenerate the reference schema: `python scripts/dump_schema.py`.

### 4. A route (optional)

`router.py`:

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from packs.metabolomics.models import MetaboliteFeature

router = APIRouter(prefix="/metabolites", tags=["metabolomics"])


@router.get("/{hmdb_id}")
async def get_metabolite(hmdb_id: str, session: AsyncSession = Depends(get_session)):
    row = (
        await session.execute(select(MetaboliteFeature).where(MetaboliteFeature.hmdb_id == hmdb_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Metabolite not found")
    return {"feature_id": row.feature_id, "hmdb_id": row.hmdb_id, "formula": row.formula}
```

A pack's routes must not reuse a core path; the test suite checks the core
routes are all still there.

### 5. Tests

`tests/test_metabolomics_pack.py`:

```python
import pytest

import packkit
from packs.metabolomics import PACK

pytestmark = pytest.mark.skipif(
    "metabolomics" not in {p.name for p in packkit.enabled()}, reason="pack is off"
)


async def test_migrations_add_its_tables(migrate):
    assert "metabolite_features" in await migrate([PACK])
```

Run the pack's tests, and the core alone to check nothing in the core now
depends on the pack:

```bash
cd apps/api
pytest packs/metabolomics
PACKS=none pytest tests
```

## A pack in its own distribution

Install it next to the API and register `PACK` under the `studybase.packs`
entry-point group:

```toml
# pyproject.toml of the pack's distribution
[project.entry-points."studybase.packs"]
metabolomics = "studybase_metabolomics:PACK"
```

Its `models`, `router` and `seed` are then module paths inside that
distribution, and `migrations` an absolute path to its migrations directory.
