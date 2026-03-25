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
pip install -r apps/api/requirements.txt
```

Ensure the API server is running and `ADMIN_API_KEY` is set in your environment (or in `apps/api/.env`).

---

## Running the Ingestion Script

```bash
python apps/api/scripts/ingest_study.py \
  --manifest path/to/study_manifest.json \
  --api-url http://localhost:8000 \
  --admin-key your_admin_key
```

| Flag | Required | Description |
|---|---|---|
| `--manifest` | ✅ | Path to the study manifest JSON file |
| `--api-url` | ✅ | Base URL of the running FastAPI instance |
| `--admin-key` | ✅ | Value of the `ADMIN_API_KEY` environment variable |

---

## Manifest Format

A complete manifest follows this top-level structure:

```json
{
  "study": { ... },
  "datasets": [ ... ]
}
```

### `study` block

```json
{
  "name": "Time-course RNA-seq of macrophage activation",
  "description": "LPS-stimulated THP-1 cells sampled at 0h, 4h, 8h, 24h.",
  "publication": {
    "doi": "10.1000/xyz123",
    "title": "Macrophage activation dynamics",
    "authors": ["Smith J", "Doe A"]
  },
  "ontology": {
    "ncbi_taxon_id": 9606,
    "disease": "DOID:0001816",
    "tissue": "UBERON:0002371",
    "cell_type": "CL:0000235"
  },
  "accessions": {
    "geo": "GSE123456",
    "sra": "SRP123456"
  }
}
```

!!! warning "Ontology field types"
    `ncbi_taxon_id` must be an **integer** (e.g., `9606`), not a string.

### `datasets` block

Each entry in the `datasets` array describes one dataset:

```json
{
  "name": "LPS time-course 0-24h",
  "description": "Whole-transcriptome RNA-seq across four timepoints.",
  "modality": "rna_seq",
  "time_unit": "hours",
  "timepoints": [
    { "label": "0h", "description": "Baseline / control" },
    { "label": "4h" },
    { "label": "8h" },
    { "label": "24h" }
  ],
  "samples": [ ... ],
  "features": [ ... ]
}
```

#### Modality-specific requirements

| Modality | Required fields |
|---|---|
| `rna_seq` | `accessions.geo` or `accessions.sra` in the study block |
| `proteomics` | (none beyond standard fields) |
| `ptm` | `accessions.pride` or `accessions.proteomexchange` in the study block |
| `time_series` | `time_unit` in the dataset block |

!!! tip
    Validation is enforced by `apps/api/manifest_schema.py`. Run it locally before submitting:
    ```bash
    python -c "
    import json, sys
    sys.path.insert(0, 'apps/api')
    from manifest_schema import StudyManifest
    data = json.load(open('my_manifest.json'))
    StudyManifest(**data)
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

Ontology completeness is scored on the presence of four keys: `ncbi_taxon_id`, `disease`, `tissue`, and `cell_type`. The score (0.0–1.0) is returned in the `StudyCurationRow.ontology_completeness` field.

---

## Audit Trail

Every change to studies, datasets, and measurements is automatically captured in the `audit_logs` table by a PostgreSQL trigger.

| Method | Path | Query params | Description |
|---|---|---|---|
| `GET` | `/audit-logs` | `limit`, `offset` | Paginated list of audit entries |

Each entry includes `table_name`, `record_id`, `operation` (`INSERT`/`UPDATE`/`DELETE`), `old_data`, `new_data`, and `changed_at`.
