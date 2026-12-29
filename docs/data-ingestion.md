# Data Ingestion Guide

This guide explains how to prepare and ingest multi-omics study data into BioMedPlatform using the `ingest_study.py` CLI script and the study manifest format.

---

## Overview

Data enters the platform through a **study manifest** — a structured JSON document that describes a study, its datasets, samples, features, and measurements. The manifest is validated before any data is written to the database.

```mermaid
flowchart LR
    A[Raw Data Files] --> B[Author Manifest JSON]
    B --> C{manifest_schema.py<br/>validation}
    C -->|Valid| D[ingest_study.py]
    C -->|Invalid| E[Validation Error]
    D --> F[(PostgreSQL)]
```

---

## Prerequisites

```bash
pip install -e "apps/api[postgres]"
```

The ingestion script connects **directly to PostgreSQL** via the `DATABASE_URL` environment variable. The API server does not need to be running for ingestion.

```bash
export DATABASE_URL="postgresql+asyncpg://user:pass@localhost/biomedplatform"
```

---

## Running the Ingestion Script

Pass the path to a **study directory** that contains `study_manifest.json` as the single positional argument:

```bash
python apps/api/scripts/ingest_study.py /path/to/study_directory
```

The script will:

1. Read and validate `study_manifest.json` against the Pydantic schema.
2. Verify all declared `file_resources` filenames exist in the study directory.
3. Validate matrix CSV structure.
4. Insert all study data in a single atomic database transaction.
5. Run the QC pipeline on the ingested dataset.

| Argument | Required | Description |
|---|---|---|
| `study_directory` | ✅ | Directory containing `study_manifest.json` and all referenced data files |
| `DATABASE_URL` env var | ✅ | Async PostgreSQL connection string, e.g. `postgresql+asyncpg://user:pass@host/db` |

---

## Manifest Format

A complete manifest follows this top-level structure:

```json
{
  "study_name": "...",
  "description": "...",
  "publication": { ... },
  "ontology": { ... },
  "accessions": { ... },
  "file_resources": [ ... ],
  "datasets": [ ... ]
}
```

### `study_name` and metadata

```json
{
  "study_name": "Time-course RNA-seq of macrophage activation",
  "description": "LPS-stimulated THP-1 cells sampled at 0h, 4h, 8h, 24h.",
  "publication": {
    "doi": "10.1000/xyz123",
    "title": "Macrophage activation dynamics",
    "pmid": "12345678",
    "journal": "Nature",
    "year": 2024
  },
  "ontology": {
    "ncbi_taxon_id": 9606,
    "tissue_bto": "BTO:0000567",
    "disease_mondo": "MONDO:0004979"
  },
  "accessions": {
    "geo": "GSE123456",
    "sra": "SRP123456"
  }
}
```

!!! warning "Ontology field names and formats"
    - `ncbi_taxon_id` must be an **integer** (e.g., `9606`), not a string.
    - `tissue_bto` must match the pattern `BTO:XXXXXXX` (7 digits).
    - `disease_mondo` must match the pattern `MONDO:XXXXXXX` (7 digits).

### `file_resources` block

All data files associated with the study must be declared here. Filenames must be **relative** to the study directory (not absolute paths):

```json
"file_resources": [
  { "filename": "counts_matrix.csv", "file_type": "text/csv" },
  { "filename": "sample_metadata.csv", "file_type": "text/csv", "checksum_md5": "d41d8cd98f00b204e9800998ecf8427e" }
]
```

### `datasets` block

Each entry in the `datasets` array describes one dataset:

```json
{
  "name": "LPS time-course 0-24h",
  "description": "Whole-transcriptome RNA-seq across four timepoints.",
  "modality": "rna_seq",
  "matrix_file": "counts_matrix.csv",
  "sample_metadata_file": "sample_metadata.csv"
}
```

#### Modality-specific requirements

The modalities, and the rules that come with them, are those of the
[packs](packs.md) switched on. The core accepts `generic` datasets (features of
type `custom`) with no further rules. The built-in packs add:

| Pack | Modality | Required (one of) | Accession keys | Ontology keys | Value types (trajectory scale) |
|---|---|---|---|---|---|
| core | `generic` | none | | `ncbi_taxon_id` (required), `tissue_bto`, `disease_mondo` | |
| `epigenomics` | `epigenomics` | `accessions.geo` or `accessions.sra` or `accessions.encode` | `geo`, `sra`, `encode` | `genome_assembly` | `peak_signal` linear, `peak_count` linear, `peak_log2_fold_enrichment` log |
| `lipidomics` | `lipidomics` | `accessions.metabolights` or `accessions.metabolomics_workbench` | `metabolights`, `metabolomics_workbench` |  | `lipid_intensity` linear, `lipid_concentration` linear, `lipid_log2_intensity` log |
| `metabolomics` | `metabolomics` | `accessions.metabolights` or `accessions.metabolomics_workbench` | `metabolights`, `metabolomics_workbench` |  | `metabolite_intensity` linear, `metabolite_concentration` linear, `metabolite_log2_intensity` log |
| `methylation` | `methylation` | `accessions.geo` or `accessions.arrayexpress` or `accessions.ega` | `geo`, `arrayexpress`, `ega` | `genome_assembly` | `methylation_beta` linear, `methylation_m_value` log |
| `microbiome` | `microbiome` | `accessions.sra` or `accessions.bioproject` or `accessions.mgnify` | `sra`, `bioproject`, `mgnify` | `environment_envo` | `taxon_count` linear, `taxon_relative_abundance` linear, `taxon_clr` log |
| `proteomics` | `proteomics` | `accessions.pride` or `accessions.proteome_exchange` or `accessions.massive` or `accessions.jpost` | `pride`, `proteome_exchange`, `massive`, `jpost` |  | `protein_intensity` linear, `protein_lfq` linear, `protein_log2_intensity` log, `protein_tmt_log2_ratio` log |
| `ptm` | `ptm` | `accessions.pride` or `accessions.proteome_exchange` | `pride`, `proteome_exchange` | `mod_unimod` | `ptm` linear, `ptm_intensity` linear, `ptm_log2_ratio` log |
| `rnaseq` | `rna_seq` | `accessions.geo` or `accessions.sra` | `geo`, `sra` |  | `rna_count` linear, `rna_tpm` linear, `rna_log2_cpm` log, `rna_log2_fold_change` log |
| `scrnaseq` | `scrna_seq` | `accessions.geo` or `accessions.sra` or `accessions.arrayexpress` | `geo`, `sra`, `arrayexpress` | `cell_type_cl` | `scrna_count` linear, `scrna_log1p_normalized` log |
| `timeseries` | `time_series` | `time_unit` in the dataset block |  |  |  |
| `variants` | `variants` | `accessions.dbgap` or `accessions.ega` or `accessions.bioproject` or `accessions.sra` | `ega`, `bioproject`, `sra`, `dbgap` | `genome_assembly` | `variant_dosage` linear, `variant_allele_frequency` linear |

Other keys in `ontology` and `accessions` are kept as given (they are not
checked, and not dropped).

#### Checking a manifest before uploading

The manifest is published as JSON Schema: `docs/study_manifest.schema.json`
covers every available pack, and a running API serves the schema for the packs
switched on at `GET /manifest/schema`. Any JSON Schema validator can check a
manifest with it; the cross-field rules above (which accession a modality
needs) are checked by the API at ingest.

!!! tip
    Validation is enforced by `apps/api/manifest_schema.py`. Run it locally before submitting:
    ```bash
    python -c "
    import json, sys
    sys.path.insert(0, 'apps/api')
    from manifest_schema import StudyManifest
    data = json.load(open('my_manifest.json'))
    StudyManifest.model_validate(data)
    print('Manifest is valid ✓')
    "
    ```

---

## Dataset Versioning

When updated data is available for an existing dataset, create a new version rather than overwriting:

```bash
curl -X POST http://localhost:8000/datasets/{id}/new-version \
  -H "Authorization: Bearer your_admin_key" \
  -H "Content-Type: application/json" \
  -d '{"name": "LPS time-course v2", "modality": "rna_seq", "description": "Reprocessed with updated pipeline"}'
```

This:

1. Creates a new `datasets` row with `version = old_version + 1` and `version_tag = "v2"`.
2. Sets `is_archived = true` on the previous version.
3. Links the new row to the previous via `previous_version_id`.

Retrieve only the latest (non-archived) datasets:

```bash
GET /datasets                          # returns is_archived=false by default
GET /datasets?version_tag=v2           # filter to a specific tag
GET /datasets?include_archived=true    # include all versions
```

---

## Quality Control

After ingestion, trigger the QC pipeline to compute per-dataset metrics:

```python
import asyncio, sys
sys.path.insert(0, "apps/api")
from validate_dataset_qc import run_qc_pipeline

asyncio.run(run_qc_pipeline(dataset_id=42))
```

QC results are stored in `datasets.dataset_qc_metrics` (JSONB) and exposed via `GET /datasets/{id}`. A dataset's status transitions to `"requires_curator_review"` when QC flags are raised, or `"ok"` when all checks pass.

---

## Curator Dashboard

After ingestion and QC, curators can review ontology completeness and update metadata via the web UI at `/admin/curation` or the API:

```bash
# Get curation overview
curl -H "Authorization: Bearer your_admin_key" \
  http://localhost:8000/admin/curation

# Update a study's ontology
curl -X PATCH \
  -H "Authorization: Bearer your_admin_key" \
  -H "Content-Type: application/json" \
  -d '{"ontology": {"ncbi_taxon_id": 9606, "disease": "DOID:0001816", "tissue": "UBERON:0002371", "cell_type": "CL:0000235"}}' \
  http://localhost:8000/admin/studies/1/ontology
```

Ontology completeness is the fraction of four concepts that have a non-null value: taxon (`ncbi_taxon_id`), disease (`disease_mondo` or `disease`), tissue (`tissue_bto` or `tissue`) and cell type (`cell_type_cl` or `cell_type`). The score (0.0–1.0) is returned in the `StudyCurationRow.ontology_completeness` field.

---

## Audit Trail

Every change to studies, datasets, and measurements is automatically captured in the `audit_logs` table by a PostgreSQL trigger.

| Method | Path | Query params | Description |
|---|---|---|---|
| `GET` | `/audit-logs` | `limit`, `offset` | Paginated list of audit entries |

Each entry includes `table_name`, `record_id`, `operation` (`INSERT`/`UPDATE`/`DELETE`), `old_data`, `new_data`, and `changed_at`.
