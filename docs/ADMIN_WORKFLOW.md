# Admin Workflow — Studybase

> **Audience:** Lead curator / sole maintainer.  
> **Purpose:** A chronological, day-to-day operational playbook — from the moment the IDE opens to the moment it closes.

---

## Table of Contents

1. [The Morning Spin-Up](#1-the-morning-spin-up)
2. [The Curation Loop](#2-the-curation-loop)
3. [UI Verification — The "Eyeball" Test](#3-ui-verification-the-eyeball-test)
4. [Debugging & Fixing — The "Oh No" Scenarios](#4-debugging-fixing-the-oh-no-scenarios)
5. [The Evening Teardown & Backup](#5-the-evening-teardown-backup)
6. [Data Lifecycle & System Maintenance](#6-data-lifecycle-system-maintenance)

---

## 1. The Morning Spin-Up

### 1.1 Start the Full Stack

From the **repository root**, run the managed start-up script.  
This builds Docker images if necessary, then starts **all four services** in detached mode: the PostgreSQL database (`db`), the MinIO object store (`minio`), the FastAPI backend (`api`), and the Next.js web frontend (`web`).

```bash
./infra/docker/docker_up.sh
```

You should see output similar to:

```
[INFO]  Building images and starting the stack …
[INFO]  Stack is up. Running containers:
NAME        IMAGE          STATUS
db          postgres:14    Up 5 seconds
minio       minio/minio    Up 4 seconds
api         platform-api   Up 3 seconds
web         platform-web   Up 2 seconds
```

Ports claimed by the stack:

| Service | Host port |
| --- | --- |
| PostgreSQL (`db`) | 5432 |
| MinIO API (`minio`) | 9000 |
| MinIO Console (`minio`) | 9001 |
| FastAPI (`api`) | 8000 |
| Next.js (`web`) | 3000 |

> **Note for developers (hot-reloading):** `./infra/docker/docker_up.sh` starts the Next.js frontend in a container on port 3000. If you want local hot-reloading instead, stop the containerised web service first (`docker compose -f infra/docker-compose.yml stop web`), then run `cd apps/web && npm run dev` in a separate terminal. For routine curation the containerised web at `http://localhost:3000` is sufficient.

### 1.2 Pre-Work Health Checks

Before doing anything else, confirm all services are responding correctly.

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

**Verify the Next.js frontend is running:**

Open `http://localhost:3000` in your browser. You should see the web application load without errors. If the page fails to load, check that `./infra/docker/docker_up.sh` completed successfully and that the API health check above returns `{ "status": "ok" }` before proceeding.

---

## 2. The Curation Loop

This is the exact four-step workflow for ingesting a new study.

### Step 1 — Create the Staging Folder

When the stack is running, the API container uses a Docker volume mounted at `/data/storage` inside the container. To keep file paths consistent between ingestion and the API (so download links work correctly), **all staging and ingestion must happen from inside the API container**.

Open a shell in the API container:

```bash
./infra/docker/docker_interactive.sh api
```

Inside the container, create a dedicated directory under `/data/storage` using a clear, slug-friendly name that matches the study's primary accession:

```bash
mkdir -p /data/storage/GSE123456
```

### Step 2 — Draft `study_manifest.json`

Inside the container shell, create `/data/storage/GSE123456/study_manifest.json` (use `nano` or `vi`, which are available in the container).  
The manifest **must** conform to the strict Pydantic v2 `StudyManifest` schema. Pay close attention to the following rules:

| Field | Rule |
| --- | --- |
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

You can do a quick dry-run **inside the container** to confirm the manifest validates before ingestion:

```bash
python -c "
import json, sys
from manifest_schema import StudyManifest
data = json.load(open('/data/storage/GSE123456/study_manifest.json'))
StudyManifest(**data)
print('Manifest is valid ✓')
"
```

### Step 3 — Place the Raw Data Files

From a **host** terminal, copy the raw PDFs and matrix CSVs into the container's storage volume using `docker cp`:

```bash
# Get the API container name
API_CONTAINER=$(docker compose -f infra/docker-compose.yml ps -q api)

docker cp ~/Downloads/counts_matrix.csv    ${API_CONTAINER}:/data/storage/GSE123456/
docker cp ~/Downloads/sample_metadata.csv  ${API_CONTAINER}:/data/storage/GSE123456/
docker cp ~/Downloads/manuscript.pdf       ${API_CONTAINER}:/data/storage/GSE123456/
```

Every filename listed in `file_resources` inside the manifest **must** exist as a physical file under `/data/storage/GSE123456/` inside the container, or the ingestion script will reject the payload before touching the database.

### Step 4 — Execute the Ingestion Script

Run the ingestion script **inside the API container** (where the database connection and storage volume are already configured). If you exited the container shell earlier, re-enter it first:

```bash
./infra/docker/docker_interactive.sh api
```

Then, inside the container:

```bash
python /app/scripts/ingest_study.py /data/storage/GSE123456
```

### Reading the Logger Output

The script emits timestamped log lines to stdout. Here is how to interpret them:

| Log line (example) | Meaning |
| --- | --- |
| `2024-03-10T12:34:56 [INFO] ingest_study: Manifest valid: study='…', 1 dataset(s)` | Pydantic schema passed |
| `2024-03-10T12:34:56 [INFO] ingest_study: All 3 declared file(s) verified on disk.` | Physical files confirmed |
| `2024-03-10T12:34:57 [INFO] ingest_study: Matrix OK: 48 features × 12 samples, 0 NaN values will be skipped.` | CSV structure is valid |
| `2024-03-10T12:34:57 [INFO] ingest_study: Transaction committed successfully.` | Data is in the database |
| `2024-03-10T12:34:57 [INFO] ingest_study: QA validation pipeline completed for all datasets.` | QC step finished without errors |
| `2024-03-10T12:34:57 [WARNING] ingest_study: QA validation pipeline completed with one or more errors; see warnings above.` | QC warnings raised; ingested data is preserved, but review the warnings |
| `2024-03-10T12:34:56 [CRITICAL] ingest_study: Manifest validation failed: …` | Pydantic rejected the manifest (see Section 4.1) |
| `2024-03-10T12:34:57 [CRITICAL] ingest_study: Ingestion aborted due to database error: …` | DB write failed; transaction was rolled back |

A clean ingestion ends with exit code `0`. Exit code `1` means a validation or I/O error (nothing written); exit code `2` means a database error (transaction rolled back). QA warnings alone do **not** cause a non-zero exit code — the ingested data is preserved and the QC status can be reviewed via the Curator Dashboard.

---

## 3. UI Verification — The "Eyeball" Test

After a successful ingestion, open `http://localhost:3000` and walk through these checks.

### 3.1 Check the Study List

1. Navigate to the **Studies** or **Datasets** listing page.
2. Confirm the newly ingested study appears at or near the top of the list.
3. Verify the study name, accession, and organism fields are populated correctly.

### 3.2 Verify the Matrix Heatmap (Canvas-Based, Non-WebGL)

1. Click the new study to open the dataset detail page.
2. Select the **Heatmap** tab (if not already active).
3. The `HeatmapCanvas` component renders the matrix on a single `<canvas>` element with virtual scrolling (not WebGL) and loads data in **500-feature paginated chunks** via the `/matrix-proxy` API. Confirm:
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
| --- | --- |
| `geo: String should match pattern '^GSE\d+$'` | Remove spaces or non-numeric suffix from the GEO accession |
| `time_unit is required when modality is 'time_series'` | Add `"time_unit": "hours"` to the dataset block |
| `matrix_file 'counts.csv' is not listed in file_resources` | Add `{ "filename": "counts.csv", "file_type": "text/csv" }` to `file_resources` |
| `FileNotFoundError: counts.csv` | Copy the missing file into `/data/storage/GSE123456/` inside the container |

### 4.2 Database Inspection

If data looks wrong on the frontend (missing rows, garbled values), drop directly into `psql` to query the live database:

```bash
./infra/docker/docker_interactive.sh postgres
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
./infra/docker/docker_logs.sh api
```

Use `./infra/docker/docker_logs.sh db` for PostgreSQL logs or `./infra/docker/docker_logs.sh web` for Next.js logs. Press `Ctrl-C` to stop following.

**Open an interactive shell inside the API container** (e.g. to inspect the file system or run a one-off Python snippet):

```bash
./infra/docker/docker_interactive.sh api
```

**Open an interactive shell inside the database container:**

```bash
./infra/docker/docker_interactive.sh db
```

---

## 5. The Evening Teardown & Backup

### 5.1 Backup First — Always

> **Before shutting down, always run the backup script.** Skipping this step risks losing a full day of curation work.

```bash
./infra/docker/backup.sh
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
./infra/docker/docker_down.sh
```

---

### ⚠️ 5.3 Nuclear Option — DANGER

> **🚨 WARNING: The following command is IRREVERSIBLE. Run it only if you intend to wipe the entire platform and start completely from scratch.**

```bash
./infra/docker/docker_purge.sh
```

**This will permanently and irrecoverably delete:**

- The **PostgreSQL database volume** (`db_data`) — all studies, datasets, measurements, and audit logs.
- The **MinIO object-storage volume** (`minio_data`) — all stored files.
- The **API file-storage volume** (`api_storage`) — all local storage.
- All orphaned containers and networks.

The script will prompt you to type `I UNDERSTAND` before proceeding. There is no undo.

**Only use `./infra/docker/docker_purge.sh` when:**

- You need to reset a corrupted or irrecoverable database volume.
- You are intentionally rebuilding the platform from a clean state.
- You have verified that a valid backup exists in `backups/` or an external location.

After a purge, rebuild the stack with:

```bash
./infra/docker/docker_up.sh
```

---

## 6. Data Lifecycle & System Maintenance

This section documents the four operational maintenance scripts. Run all commands **inside the API container** (enter with `./infra/docker/docker_interactive.sh api`) unless noted otherwise.

---

### 6.1 Updating Study Metadata — `update_metadata.py`

**When to use:** After a study is published and receives a DOI, or when a curation error is discovered in the title, description, ontology terms, or accession IDs. This script updates *only* the top-level metadata; it never touches matrices or measurements.

**Workflow:**

1. Copy the current `study_manifest.json` to your workstation and apply the change (e.g. add the DOI to the `publication` block, correct an ontology term).
2. Copy the modified file back into the container:
   ```bash
   docker cp ~/updated_manifest.json ${API_CONTAINER}:/data/storage/GSE123456/study_manifest.json
   ```
3. Enter the API container and run:
   ```bash
   python /app/scripts/update_metadata.py <study_id> --manifest /data/storage/GSE123456/study_manifest.json
   ```

**What the script updates:**

| Field | Notes |
|-------|-------|
| `name` (title) | Set from `study_name` in the manifest |
| `description` | Free-text description |
| `publication` | JSONB — title, DOI, PMID, journal, year |
| `accessions` | JSONB — GEO, SRA, PRIDE, ProteomeXchange IDs |
| `ontology` | JSONB — ncbi_taxon_id, tissue, disease, cell_type |

> **Safety guarantee:** The manifest is passed through the full Pydantic v2 `StudyManifest` validator before any database write. If the JSON is malformed or fails a cross-validation rule, the script logs exact errors and exits with code `1` without touching the database.

**Example — adding a DOI after publication:**

```bash
python /app/scripts/update_metadata.py 42 \
  --manifest /data/storage/GSE123456/study_manifest.json
```

Expected output:
```
[INFO] update_metadata: Manifest validated successfully: study_name='…', 2 dataset(s).
[INFO] update_metadata: Metadata update committed for study id=42 ('…').
```

---

### 6.2 Deleting a Botched Study — `delete_study.py`

**When to use:** A study was ingested with corrupted data, a wrong manifest, or test data that needs to be purged from production.

> **⚠ WARNING:** This operation is irreversible. It permanently deletes the study record, all associated datasets, samples, features, measurements, files, and the physical files on disk.

**Workflow:**

```bash
python /app/scripts/delete_study.py <study_id>
```

The script will:

1. Print the study title so you can confirm you have the right record.
2. Prompt you to **type the exact numeric `study_id`** to confirm. Any typo aborts immediately.
3. Delete the database row inside an atomic transaction; the database enforces cascading deletion to all related child tables via `ON DELETE CASCADE` foreign keys.
4. Only after the commit succeeds, delete the physical files from disk.

**Example:**

```
Study found:
  ID    : 7
  Title : Test ingestion — do not publish

⚠️  This will permanently delete the study and ALL associated data.

To confirm, type the exact study_id (7): 7
[INFO] delete_study: Phase 1 complete — study id=7 ('Test ingestion — do not publish') deleted from database.
[INFO] delete_study: Phase 2 complete — 3 physical file(s) deleted.
```

**Always run `./infra/docker/backup.sh` before deleting a study.**

---

### 6.3 Weekly Storage Audit — `audit_storage.py`

**When to use:** Run weekly (or after any bulk deletion) to detect two classes of inconsistency:

| Class | Log level | Meaning |
|-------|-----------|---------|
| Missing from disk | `ERROR` | A `files` table row points to a path that no longer exists on disk |
| Orphaned on disk | `WARNING` | A file exists on disk but has no corresponding `files` table row |

**Read-only audit (recommended first pass):**

```bash
python /app/scripts/audit_storage.py
```

**Interactive cleanup of orphaned files:**

```bash
python /app/scripts/audit_storage.py --clean-orphans
```

The `--clean-orphans` flag prompts:
```
Are you sure you want to permanently delete 12 orphaned file(s)? [yes/no]:
```
Type `yes` to proceed. Any other answer aborts without deleting anything.

**Environment variables:**

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | — | Required async PostgreSQL URL |
| `STORAGE_DIR` | `./storage` | Root directory to scan |

**Scheduling tip:** Add a weekly cron job inside the API container or a CI/CD scheduled pipeline:

```bash
0 2 * * 1  docker compose -f infra/docker-compose.yml exec -T api \
  python /app/scripts/audit_storage.py >> /var/log/audit_storage.log 2>&1
```

---

### 6.4 Monthly Postgres Optimization — `optimize_db.sh`

**When to use:** Run monthly, or immediately after any bulk deletion (e.g. after using `delete_study.py` to remove a large study), to keep the query planner statistics accurate and reclaim physical disk space.

The script lives in the **repository root** and is run from the **host** (not inside a container).

**Standard run — update query planner statistics (no exclusive locks; does not block normal traffic):**

```bash
./infra/docker/optimize_db.sh
```

This runs `VACUUM ANALYZE;` which refreshes planner statistics. It does not take exclusive locks and does not block normal reads or writes, making it safe to run while the platform is under load.

**Deep run — physically rewrite tables and return space to OS:**

```bash
./infra/docker/optimize_db.sh --deep
```

This runs `VACUUM FULL;`, which **acquires an exclusive lock on each table** — the database will be unresponsive for the duration. The script warns you and requires you to type `I UNDERSTAND` before proceeding. Schedule this during a maintenance window.

> **Recommended schedule:**
> - `./infra/docker/optimize_db.sh` — monthly (or after any batch deletion)
> - `./infra/docker/optimize_db.sh --deep` — quarterly, during a maintenance window, after deleting a large volume of measurements

**Environment overrides:**

| Variable | Default | Description |
|----------|---------|-------------|
| `COMPOSE_FILE` | `infra/docker-compose.yml` | Path to Compose file |
| `DB_SERVICE` | `db` | Compose service name for PostgreSQL |
| `DB_NAME` | `studybase_db` | Database name |
| `DB_USER` | `postgres` | Database user |
