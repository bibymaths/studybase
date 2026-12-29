# Studybase

A data-catalogue template for multi-omics research data: studies, datasets,
samples, features and measurements with validated manifests, versions, QC,
curation, audit, search and export. Data types come from packs (RNA-seq, PTM,
time series, proteomics, metabolomics, lipidomics, single-cell RNA-seq,
variants, epigenomics, DNA methylation, microbiome, or your own).

It runs on SQLite with local files and needs no Docker or root; PostgreSQL and
Docker Compose are optional.

## Use this template

1. On GitHub, **Use this template → Create a new repository**, then clone it.
2. Give it your project's name (it rewrites the template's names, licence
   holder, contact and packs, and removes the template-only files):

   ```bash
   python scripts/init_project.py --name "Acme Omics" --slug acme-omics \
       --author "Ada Lovelace" --email ada@acme.example --repository acme/acme-omics \
       --packs all            # or e.g. rnaseq,timeseries, or none
   git diff                   # review, then commit
   ```

   `--dry-run` shows what would change. See `python scripts/init_project.py --help`.
3. Fill in the bracketed fields of `TERMS_OF_USE.md`, and your links in
   `apps/web/src/project.config.ts`.
4. Run it: [docs/new-project.md](docs/new-project.md) walks from here to a first
   ingested, curated and exported study. See also [docs/deployment.md](docs/deployment.md) (with or without Docker)
   and [docs/packs.md](docs/packs.md) (switching packs on, writing your own).

Licence: MIT ([LICENSE](LICENSE)); see also the [scientific disclaimer](DISCLAIMER.md).

### Its sibling: platform-template

[platform-template](https://github.com/bibymaths/platform-template) is the
job-runner template on the same stack. Studybase catalogues data; the job
runner runs analyses. A project can use either, or both side by side (one
database server, one login with the same `JWT_SECRET`, one S3 bucket with a
prefix each). The two keep the same conventions (init script, `.env`
settings, auth modes, CI layout, Python and Node versions, docs layout):
see [docs/conventions.md](docs/conventions.md).

## Architecture Overview

```
studybase/
├── apps/
│   ├── api/          # Python / FastAPI backend
│   └── web/          # Next.js 14 App Router frontend
├── packages/
│   ├── db/           # schema.sql, generated from the migrations (reference only)
│   └── ui/           # Shared React component library (@studybase/ui)
└── infra/
    └── docker-compose.yml
```

### Backend (`apps/api`)

| File | Purpose |
|------|---------|
| `main.py` | FastAPI app set-up: migrations at start-up, routers |
| `routers/` | Endpoints, one module per area (studies, datasets, records, matrix, files, search, trajectory, curation, audit_logs, health) |
| `deps.py` | Shared dependencies: cursor pagination, the admin check |
| `packkit.py`, `packs/` | Data-type packs: RNA-seq, PTM, time series, proteomics, metabolomics, lipidomics, single-cell RNA-seq, variants, epigenomics, DNA methylation, microbiome; `PACKS` in `.env` switches them on (see `docs/packs.md`) |
| `models.py` | SQLAlchemy ORM models (async-safe) |
| `schemas.py` | Pydantic v2 response/request models |
| `manifest_schema.py` | Pydantic v2 study manifest validation (ontology, accessions) |
| `seed.py` | Reproducible dummy data for local development |
| `database.py` | Async engine, session factory, dependency injection |
| `config.py` | Pydantic-settings configuration with env var override |

### Database (`apps/api/models.py` + `apps/api/alembic/`)

SQLite by default, PostgreSQL through `DATABASE_URL`. The models are the one source of the schema; Alembic migrations in `apps/api/alembic/versions` build and upgrade databases, and `packages/db/schema.sql` is generated from them for reference. Core entities: `studies → datasets → (timepoints, samples, features, measurements, files)`. Modality extensions: `gene_features`, `expression_measurements`, `proteins`, `peptides`, `ptm_sites`, `ptm_measurements`.

### Frontend (`apps/web`)

Next.js 14 App Router with the following pattern:
- **Server components** fetch data using `API_INTERNAL_URL` (Docker-internal DNS)
- **Client components** render TanStack Table-backed data tables
- **Next.js API routes** under `src/app/api/` proxy browser requests to the backend

### Shared UI (`packages/ui`)

Reusable `"use client"` components: `DataTable`, `RecordTabs`, `MatrixView`, `BrowseShell`.

---

## Core Data Model

```
studies  (ontology JSONB, accessions JSONB)
  └── datasets (modality: rna_seq | ptm | time_series)
        ├── timepoints
        ├── samples  (→ timepoint)
        │     └── measurements (→ feature, → timepoint)
        ├── features (feature_type: gene | protein | peptide | ptm_site | ...)
        └── files
```

Modality-specific sub-tables extend `features`:

| Modality | Feature table | Measurement table |
|----------|--------------|-------------------|
| RNA-seq  | `gene_features` | `expression_measurements` |
| PTM      | `proteins`, `peptides`, `ptm_sites` | `ptm_measurements` |

### JSONB Ontology

Each study carries a `ontology` JSONB column with structured controlled-vocabulary terms:

| Key | Type | Example |
|-----|------|---------|
| `ncbi_taxon_id` | `int` | `9606` (Homo sapiens) |
| `disease` | `str` | `"MONDO:0004975"` |
| `tissue` | `str` | `"UBERON:0002048"` |
| `cell_type` | `str` | `"CL:0000236"` |

The search endpoint performs exact-match JSONB filters on these keys alongside full-text search (GIN-indexed `search_vector` tsvector).

### Repository Accessions

The `accessions` JSONB column on `studies` tracks public repository submissions. Ingestion enforces cross-validation rules:

| Modality | Required accession |
|----------|--------------------|
| `rna_seq` | NCBI GEO (`GSE…`) **or** SRA (`SRP…`) |
| `ptm` | PRIDE (`PXD…`) **or** ProteomeXchange (`PXD…`) |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/studies` | List studies (cursor pagination, `?cursor=<id>`; returns records with `id > cursor`) |
| GET | `/datasets?study_id=` | List datasets (cursor pagination) |
| GET | `/samples?dataset_id=` | List samples with timepoint (cursor pagination) |
| GET | `/features?dataset_id=&feature_type=` | List features (cursor pagination) |
| GET | `/measurements?sample_id=&feature_id=` | List measurements (cursor pagination) |
| GET | `/datasets/{id}/matrix` | Matrix preview (samples × features) |
| GET | `/datasets/{id}/versions` | List dataset versions |
| POST | `/datasets/{id}/new-version` | Archive current version and create next |
| GET | `/search` | Semantic full-text search on studies with JSONB ontology filters |
| GET | `/search/autocomplete` | Autocomplete suggestions for the search bar |
| POST | `/search` | Legacy sample + feature name search |
| GET | `/features/trajectory` | Expression trajectory for a feature across all public datasets |
| GET | `/files/{id}` | Download a stored file |
| GET | `/admin/curation` | Curation dashboard (admin) |
| PATCH | `/admin/studies/{id}/ontology` | Update study ontology terms (admin) |
| GET | `/audit-logs` | Audit log stream (admin) |

API documentation is auto-generated at `http://localhost:8000/docs`.

---

## Local Development

### Prerequisites

- Docker ≥ 20 with Compose plugin (`docker compose`)
- Python ≥ 3.11 (for running backend outside Docker)
- Node.js ≥ 20 (for running frontend outside Docker)

### Start with Docker (recommended)

```bash
# From the repo root:
cd infra
docker compose up --build -d
```

> **Schema initialisation**: the API applies the Alembic migrations when it starts
> (the core and the enabled packs). No manual schema step is needed. A database created
> from the old `schema.sql` must be marked once with
> `docker compose exec api python db_migrate.py stamp rnaseq_0001 ptm_0001`.

```bash
# Seed dummy data (run once after the first start, from the repo root):
docker compose -f infra/docker-compose.yml exec api python seed.py
```

Services:
| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| MinIO console | http://localhost:9001 |
| PostgreSQL | localhost:5432 |

### Run backend outside Docker

```bash
cd apps/api

# Create a virtual environment:
python -m venv .venv && source .venv/bin/activate

# Install dependencies (the postgres extra adds the asyncpg driver):
pip install -e ".[postgres]"
# or, with uv and the committed lock file:
# uv sync --extra postgres

# Configure database (copy and edit as needed):
cp ../../infra/.env.example ../../infra/.env  # optional; or export DATABASE_URL

# Start the API:
uvicorn main:app --reload

# Seed the database (run once after the database is up):
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/studybase_db python seed.py
```

### Run frontend outside Docker

```bash
# Install dependencies from the repository root (npm workspaces:
# apps/web and packages/ui share one lock file):
npm ci
cd apps/web

# Create a .env.local file:
# API_INTERNAL_URL=http://localhost:8000
# NEXT_PUBLIC_API_BASE_URL=http://localhost:8000

# Start the dev server:
npm run dev
```

### Run tests

```bash
cd apps/api
pip install -e ".[dev]"   # or: uv sync --extra dev
pytest
```

### Lint the backend

```bash
cd apps/api
ruff check .
```

---

## Infrastructure Scripts

The shell scripts in `infra/docker/` drive the Docker Compose stack and need
Docker; run them from anywhere (they work from the repository root). Without
Docker, use the Python equivalents on the configured database (SQLite or
PostgreSQL): `python apps/api/scripts/backup_db.py` and
`python apps/api/scripts/optimize_db.py`.

A set of production-grade Bash scripts lives in the **repository root** for common Docker Compose operations. All scripts use `#!/usr/bin/env bash`, `set -euo pipefail`, and colour-coded output (green = INFO, yellow = WARN, red = ERROR).

Make all scripts executable after cloning:

```bash
chmod +x *.sh
```

### `docker_up.sh` — Start the stack

Builds all images and starts every service in detached mode.

```bash
./infra/docker/docker_up.sh
```

### `docker_down.sh` — Stop the stack

Stops and removes containers and networks. **Data volumes are preserved.**

```bash
./infra/docker/docker_down.sh
```

### `docker_interactive.sh` — Drop into a container shell

Opens an interactive shell (or `psql` prompt) inside a named service container.
Falls back from `bash` to `sh` automatically for alpine-based images.

```bash
./infra/docker/docker_interactive.sh api       # bash/sh inside the FastAPI container
./infra/docker/docker_interactive.sh web       # bash/sh inside the Next.js container
./infra/docker/docker_interactive.sh db        # bash/sh inside the PostgreSQL container
./infra/docker/docker_interactive.sh postgres  # psql prompt inside the PostgreSQL container
./infra/docker/docker_interactive.sh minio     # bash/sh inside the MinIO container
```

### `backup.sh` — Database backup

Runs `pg_dump` inside the `db` container and writes a compressed archive to the
`backups/` directory, tagged with the current UTC timestamp.

```bash
./infra/docker/backup.sh
# → backups/backup_20260325T213000Z.sql.gz
```

Override defaults via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_SERVICE` | `db` | Compose service name for PostgreSQL |
| `DB_NAME` | `studybase_db` | Database name |
| `DB_USER` | `postgres` | Database user |
| `BACKUP_DIR` | `backups` | Directory for backup archives |

### `deploy.sh` — Zero-downtime deployment

Pulls the latest `main` branch, rebuilds images, brings the stack up in detached
mode, and waits for the database to become ready using `pg_isready`.

```bash
./infra/docker/deploy.sh
```

> **Note:** `seed.py` is a local-development tool only. For production schema
> changes, add your migration command (e.g. `alembic upgrade head`) inside
> `deploy.sh` after the "Step 4" database-readiness loop.

Override defaults via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `GIT_BRANCH` | `main` | Branch to pull before deploying |
| `DB_READY_TIMEOUT` | `60` | Seconds to wait for DB readiness |
| `DB_READY_INTERVAL` | `3` | Seconds between `pg_isready` retries |

### `docker_update.sh` — Force-rebuild with latest base images

Stops the stack, force-pulls all upstream base images (`postgres:14`,
`node:20-alpine`, `python:3.11-slim`, `minio/minio`), and rebuilds every service
image with `--no-cache --pull`.

```bash
./infra/docker/docker_update.sh
```

### `docker_purge.sh` — ⚠ Destroy all data (DANGER)

Runs `docker compose down -v --remove-orphans`, permanently deleting all data
volumes (PostgreSQL, MinIO, API storage). **This is irreversible.**

The script will not proceed until you type **`I UNDERSTAND`** at the prompt.
Any other input aborts immediately without making any changes.

```bash
./infra/docker/docker_purge.sh
```

### `optimize_db.sh` — PostgreSQL VACUUM helper

Drops into the running Postgres container and optimises the database.

```bash
# Standard: update query-planner statistics (no exclusive locks; does not block normal traffic)
./infra/docker/optimize_db.sh

# Deep: rewrite tables and return reclaimed space to OS (acquires exclusive locks — use during maintenance window)
./infra/docker/optimize_db.sh --deep
```

Override defaults via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `COMPOSE_FILE` | `infra/docker-compose.yml` | Path to Compose file |
| `DB_SERVICE` | `db` | Compose service name for PostgreSQL |
| `DB_NAME` | `studybase_db` | Database name |
| `DB_USER` | `postgres` | Database user |

---

### Data Lifecycle Scripts (`apps/api/scripts/`)

Three Python scripts manage the lifecycle of ingested studies. Run them **inside the API container** (`./infra/docker/docker_interactive.sh api`).

| Script | Purpose |
|--------|---------|
| `delete_study.py <study_id>` | Surgically delete a study from the database and disk (two-phase: DB cascade then filesystem) |
| `update_metadata.py <study_id> --manifest <path>` | Update title, description, and JSONB columns from a re-validated manifest; never touches measurements |
| `audit_storage.py [--clean-orphans]` | Cross-reference DB file entries against the filesystem; optionally delete untracked files |

**Quick examples:**

```bash
# Remove a botched test ingestion (prompts for confirmation)
python /app/scripts/delete_study.py 7

# Add a DOI after publication
python /app/scripts/update_metadata.py 42 --manifest /data/storage/GSE123456/study_manifest.json

# Weekly storage audit (read-only)
python /app/scripts/audit_storage.py

# Weekly storage audit + interactive orphan cleanup
python /app/scripts/audit_storage.py --clean-orphans
```

See `docs/ADMIN_WORKFLOW.md` — Section 6 for detailed usage and scheduling guidance.

---

## Environment Variables

### Backend (`apps/api`)

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/studybase_db` | Async PostgreSQL URL |
| `STORAGE_DIR` | `./storage` | Local storage path for uploaded and exported files |
| `S3_ENDPOINT_URL` | — | Optional MinIO/S3 endpoint |
| `S3_ACCESS_KEY_ID` | — | S3 access key |
| `S3_SECRET_ACCESS_KEY` | — | S3 secret key |
| `S3_BUCKET_NAME` | — | S3 bucket |

### Frontend (`apps/web`)

| Variable | Used by | Description |
|----------|---------|-------------|
| `API_INTERNAL_URL` | Server components, API proxy routes | Backend URL reachable from the Next.js server process. Use Docker-internal DNS (`http://api:8000`) in Docker, `http://localhost:8000` otherwise. |
| `NEXT_PUBLIC_API_BASE_URL` | Client-side browser code | Backend URL reachable from the browser. Must be a host-visible URL (`http://localhost:8000` in local dev). |

> **Note:** Browser components do **not** call the backend directly. They route through Next.js API proxy routes (`/api/matrix-proxy`, `/api/search`) which use `API_INTERNAL_URL` internally.

---

## Matrix Preview

The dataset detail page shows a live matrix of measurements (samples × features).

**Flow:**
1. `MatrixClient` (browser) fetches `/api/matrix-proxy?datasetId=<id>`
2. The Next.js API route `/api/matrix-proxy/route.ts` proxies to `GET /datasets/{id}/matrix`
3. The backend aggregates measurements into a `{rows, samples, summary}` response
4. The matrix is rendered as an HTML table with per-cell numeric values

---

## Troubleshooting

### `docker compose` vs `docker-compose`

Use `docker compose` (plugin) not `docker-compose` (standalone). The standalone tool is no longer maintained.

### API not reachable from frontend

- **Server components / API proxy routes**: Use `API_INTERNAL_URL=http://api:8000` (Docker internal)
- **Browser-side fetches**: Route through `/api/*` Next.js proxy routes — never call `http://api:8000` from the browser

### Schema / seed failures

`seed.py` first runs the migrations (core and enabled packs) on the configured database, then inserts the example studies whose packs are switched on. If it fails with a constraint error, check that the database was built by the migrations (or stamped with `python db_migrate.py stamp rnaseq_0001 ptm_0001`).

### Pydantic v2 migration

All schemas use `model_config = {"from_attributes": True}` instead of the v1 `orm_mode = True`. Use `model_validate(obj)` (not `from_orm(obj)`).

### Pydantic v2 data ingestion pipeline

Study manifests (`study_manifest.json`) are validated by `manifest_schema.StudyManifest` before any database writes. Key rules enforced at ingestion time:

- **Ontology** (`OntologyTerms`): `ncbi_taxon_id` must be a positive integer; `disease`, `tissue`, and `cell_type` must be valid CURIE strings (e.g. `MONDO:…`, `UBERON:…`, `CL:…`).
- **Accessions** (`RepositoryAccessions`): cross-validated per modality — `rna_seq` datasets require a GEO (`GSE…`) or SRA (`SRP…`) accession; `ptm` datasets require a PRIDE or ProteomeXchange (`PXD…`) accession.
- **Time series**: `time_unit` is required when `modality == "time_series"`.
- **File consistency**: every `matrix_file` and `sample_metadata_file` declared in a dataset must appear in the study's `file_resources` list.
- **Checksums**: `checksum_md5` in `FileResource`, when provided, must be a 32-character hex string.

Ingestion is performed by `apps/api/scripts/ingest_study.py`, which reads `DATABASE_URL` from the environment and expects a study directory containing `study_manifest.json`:

```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/studybase_db \
  python apps/api/scripts/ingest_study.py /path/to/study_dir
```

See `docs/data-ingestion.md` for a full walkthrough.

### Async ORM lazy loading

Never access SQLAlchemy lazy relationships inside an async context without eager loading. Use `selectinload(Model.relation)` in `select()` statements when relationship data is needed for serialization.

---

## Extension Patterns

See `apps/api/templates/` and `apps/web/src/templates/` for ready-to-copy scaffolding.
