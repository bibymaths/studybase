# Admin Workflow — Bioinformatics Data Platform

> **Audience:** Lead curator / sole maintainer.  
> **Purpose:** A chronological, day-to-day operational playbook — from the moment the IDE opens to the moment it closes.

---

## Table of Contents

1. [The Morning Spin-Up](#1-the-morning-spin-up)
2. [The Curation Loop](#2-the-curation-loop)
3. [UI Verification — The "Eyeball" Test](#3-ui-verification--the-eyeball-test)
4. [Debugging & Fixing — The "Oh No" Scenarios](#4-debugging--fixing--the-oh-no-scenarios)
5. [The Evening Teardown & Backup](#5-the-evening-teardown--backup)

---

## 1. The Morning Spin-Up

### 1.1 Start the Backend & Database

From the **repository root**, run the managed start-up script.  
This builds Docker images if necessary, then starts the PostgreSQL database and the FastAPI backend in detached mode.

```bash
./docker_up.sh
```

You should see output similar to:

```
[INFO]  Building images and starting the stack …
[INFO]  Stack is up. Running containers:
NAME        IMAGE        STATUS
db          postgres:16  Up 5 seconds
api         platform-api Up 3 seconds
```

### 1.2 Start the Next.js Frontend

Open a **second terminal** and start the development server with hot-reloading:

```bash
cd apps/web && npm run dev
```

The server will be available at `http://localhost:3000`.

### 1.3 Pre-Work Health Checks

Before doing anything else, confirm both services are responding correctly.

**Backend health check:**

```bash
curl -s http://localhost:8000/health | python -m json.tool
```

Expected response:

```json
{
  "status": "ok",
  "timestamp": "2024-01-01T09:00:00.000000"
}
```

**Verify the Next.js proxy is working** (the frontend proxies `/api/*` to the FastAPI backend):

```bash
curl -s http://localhost:3000/api/health | python -m json.tool
```

This should return the same `{ "status": "ok" }` payload. If it returns a `502` or connection error, check that `./docker_up.sh` completed successfully and that the API container is healthy before proceeding.

---

## 2. The Curation Loop

This is the exact four-step workflow for ingesting a new study.

### Step 1 — Create the Staging Folder

Create a dedicated directory inside the platform's storage directory (`STORAGE_DIR`, defaults to `./storage`).  
Use a clear, slug-friendly name that matches the study's primary accession.

```bash
mkdir -p storage/GSE123456
```

### Step 2 — Draft `study_manifest.json`

Create `storage/GSE123456/study_manifest.json`.  
The manifest **must** conform to the strict Pydantic v2 `StudyManifest` schema. Pay close attention to the following rules:

| Field | Rule |
|---|---|
| `accessions.geo` | Must match `^GSE\d+$` — e.g. `"GSE123456"` |
| `accessions.sra` | Must match `^SRP\d+$` — e.g. `"SRP123456"` |
| `accessions.pride` | Must match `^PXD\d+$` — e.g. `"PXD000001"` |
| `accessions.proteome_exchange` | Must match `^PXD\d+$` — e.g. `"PXD000001"` |
| `ontology.tissue_bto` | Must match `BTO:XXXXXXX` (7 digits) — e.g. `"BTO:0000567"` |
| `ontology.disease_mondo` | Must match `MONDO:XXXXXXX` (7 digits) — e.g. `"MONDO:0004979"` |
| `ontology.ncbi_taxon_id` | Must be an **integer** (e.g. `9606`), not a string |
| `datasets[].time_unit` | **Required** when `modality == "time_series"` (e.g. `"hours"`) |
| `rna_seq` modality | Requires at least one of `accessions.geo` or `accessions.sra` |
| `ptm` modality | Requires at least one of `accessions.pride` or `accessions.proteome_exchange` |

Example minimal manifest:

```json
{
  "study_name": "LPS-stimulated macrophage time-course",
  "description": "THP-1 cells sampled at 0h, 4h, 8h, 24h post-LPS stimulation.",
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
  },
  "file_resources": [
    { "filename": "counts_matrix.csv", "file_type": "text/csv" },
    { "filename": "sample_metadata.csv", "file_type": "text/csv" },
    { "filename": "manuscript.pdf", "file_type": "application/pdf" }
  ],
  "datasets": [
    {
      "name": "LPS time-course 0–24 h",
      "description": "Whole-transcriptome RNA-seq across four timepoints.",
      "modality": "time_series",
      "time_unit": "hours",
      "matrix_file": "counts_matrix.csv",
      "sample_metadata_file": "sample_metadata.csv"
    }
  ]
}
```

You can do a quick local dry-run to confirm the manifest validates before ingestion:

```bash
python -c "
import json, sys
sys.path.insert(0, 'apps/api')
from manifest_schema import StudyManifest
data = json.load(open('storage/GSE123456/study_manifest.json'))
StudyManifest(**data)
print('Manifest is valid ✓')
"
```

### Step 3 — Place the Raw Data Files

Copy or move the raw PDFs and matrix CSVs into the same staging folder:

```bash
cp ~/Downloads/counts_matrix.csv      storage/GSE123456/
cp ~/Downloads/sample_metadata.csv    storage/GSE123456/
cp ~/Downloads/manuscript.pdf         storage/GSE123456/
```

Every filename listed in `file_resources` inside the manifest **must** exist as a physical file in the study directory, or the ingestion script will reject the payload before touching the database.

### Step 4 — Execute the Ingestion Script

Run the ingestion script with the `DATABASE_URL` pointing at the running Docker container:

```bash
DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/bioinfo" \
  python apps/api/scripts/ingest_study.py storage/GSE123456
```

### Reading the Logger Output

The script emits structured log lines to stdout. Here is how to interpret them:

| Log line (example) | Meaning |
|---|---|
| `[INFO] ingest_study: Manifest validated ✓` | Pydantic schema passed |
| `[INFO] ingest_study: All file_resources present ✓` | Physical files confirmed |
| `[INFO] ingest_study: Matrix validated — 48 features × 12 samples` | CSV structure is valid |
| `[INFO] ingest_study: Transaction committed. study_id=42` | Data is in the database |
| `[INFO] ingest_study: QC pipeline complete — status=ok` | QC passed |
| `[ERROR] ingest_study: ValidationError …` | Pydantic rejected the manifest (see Section 4.1) |
| `[ERROR] ingest_study: Database error — rolling back` | DB write failed; transaction was rolled back |

A clean ingestion ends with exit code `0`. Any non-zero exit code means nothing was written to the database.

---

## 3. UI Verification — The "Eyeball" Test

After a successful ingestion, open `http://localhost:3000` and walk through these checks.

### 3.1 Check the Study List

1. Navigate to the **Studies** or **Datasets** listing page.
2. Confirm the newly ingested study appears at or near the top of the list.
3. Verify the study name, accession, and organism fields are populated correctly.

### 3.2 Verify the WebGL Matrix Heatmap

1. Click the new study to open the dataset detail page.
2. Select the **Heatmap** tab (if not already active).
3. The `HeatmapCanvas` component uses virtual scrolling and loads the matrix in **500-feature paginated chunks** via the `/matrix-proxy` API. Confirm:
   - The first chunk renders without crashing the browser tab.
   - Scrolling down triggers additional chunk fetches (observe network requests in DevTools).
   - The canvas does not flicker or go blank.

### 3.3 Verify File Download Links

1. On the dataset detail page, locate the **Files** or **Downloads** section.
2. Click each download link and confirm the file is served correctly.
3. Cross-check the filenames against the `file_resources` array in `study_manifest.json` — they must match exactly.
4. If a link returns `404`, the storage path mapping is broken; see Section 4 for debugging steps.

### 3.4 Verify Distribution & Trajectory Tabs (Optional)

- Open the **Distribution** tab and confirm the Box-and-Whisker plot renders per sample.
- Open the **Trajectory** tab, search for a known feature name, and verify the control-normalized trajectory loads across timepoints.

---

## 4. Debugging & Fixing — The "Oh No" Scenarios

### 4.1 Failed Ingestion

**What happens:** If Pydantic rejects the manifest (wrong regex, missing required field) or a CSV is malformed, the script logs an `[ERROR]` and exits with a non-zero code. **Nothing is written to the database.** SQLAlchemy wraps all inserts in a single atomic transaction; if any step fails the entire transaction is rolled back, so the database remains in a clean state.

**How to fix:**

1. Read the full `ValidationError` traceback in the terminal output. Each error includes the field path and a human-readable message.
2. Open `storage/<study_dir>/study_manifest.json` in your editor and apply the fix.
3. Re-run the ingestion script — it is safe to retry as many times as needed.

Common mistakes:

| Error message | Fix |
|---|---|
| `geo: String should match pattern '^GSE\d+$'` | Remove spaces or non-numeric suffix from the GEO accession |
| `time_unit is required when modality is 'time_series'` | Add `"time_unit": "hours"` to the dataset block |
| `matrix_file 'counts.csv' is not listed in file_resources` | Add `{ "filename": "counts.csv", "file_type": "text/csv" }` to `file_resources` |
| `FileNotFoundError: counts.csv` | Copy the missing file into the study directory |

### 4.2 Database Inspection

If data looks wrong on the frontend (missing rows, garbled values), drop directly into `psql` to query the live database:

```bash
./docker_interactive.sh postgres
```

Useful queries once inside `psql`:

```sql
-- List all studies
SELECT id, study_name, created_at FROM studies ORDER BY created_at DESC LIMIT 20;

-- Inspect a study's JSONB ontology
SELECT id, study_name, ontology FROM studies WHERE id = 42;

-- Check dataset status and QC metrics
SELECT id, name, modality, status, dataset_qc_metrics
FROM datasets
WHERE study_id = 42;

-- Count measurements for a dataset
SELECT dataset_id, COUNT(*) FROM measurements GROUP BY dataset_id;

-- Check recent audit log entries
SELECT table_name, record_id, operation, changed_at
FROM audit_logs
ORDER BY changed_at DESC
LIMIT 20;
```

### 4.3 Backend Shell & Logs

**Tail the live API logs** to catch `500 Internal Server Error` tracebacks:

```bash
docker logs -f $(docker compose -f infra/docker-compose.yml ps -q api)
```

**Open an interactive shell inside the API container** (e.g. to inspect the file system or run a one-off Python snippet):

```bash
./docker_interactive.sh api
```

**Open an interactive shell inside the database container:**

```bash
./docker_interactive.sh db
```

---

## 5. The Evening Teardown & Backup

### 5.1 Backup First — Always

> **Before shutting down, always run the backup script.** Skipping this step risks losing a full day of curation work.

```bash
./backup.sh
```

This script:

1. Runs `pg_dump` inside the `db` container.
2. Compresses the output with `gzip`.
3. Writes a timestamped archive to the `backups/` directory, e.g. `backups/backup_20240101T180000Z.sql.gz`.

Confirm the archive was created and is non-empty before proceeding:

```bash
ls -lh backups/ | tail -5
```

### 5.2 Safe Shutdown

Once the backup is confirmed, stop all containers and remove networks. **Data volumes are preserved.**

```bash
./docker_down.sh
```

---

### ⚠️ 5.3 Nuclear Option — DANGER

> **🚨 WARNING: The following command is IRREVERSIBLE. Run it only if you intend to wipe the entire platform and start completely from scratch.**

```bash
./docker_purge.sh
```

**This will permanently and irrecoverably delete:**

- The **PostgreSQL database volume** (`db_data`) — all studies, datasets, measurements, and audit logs.
- The **MinIO object-storage volume** (`minio_data`) — all stored files.
- The **API file-storage volume** (`api_storage`) — all local storage.
- All orphaned containers and networks.

The script will prompt you to type `I UNDERSTAND` before proceeding. There is no undo.

**Only use `./docker_purge.sh` when:**

- You need to reset a corrupted or irrecoverable database volume.
- You are intentionally rebuilding the platform from a clean state.
- You have verified that a valid backup exists in `backups/` or an external location.

After a purge, rebuild the stack with:

```bash
./docker_up.sh
```
