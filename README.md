# Bioinformatics Data Platform

A production-style scientific data platform for multi-omics research data management, including RNA-seq, PTM/proteomics, time-series and sequence alignment workflows.

## Architecture Overview

```
platform-dev/
├── apps/
│   ├── api/          # Python / FastAPI backend
│   └── web/          # Next.js 14 App Router frontend
├── packages/
│   ├── db/           # PostgreSQL schema (schema.sql)
│   └── ui/           # Shared React component library (@bioinfo/ui)
└── infra/
    └── docker-compose.yml
```

### Backend (`apps/api`)

| File | Purpose |
|------|---------|
| `main.py` | FastAPI app, all endpoints, cursor pagination |
| `models.py` | SQLAlchemy ORM models (async-safe) |
| `schemas.py` | Pydantic v2 response/request models |
| `jobs.py` | Alignment algorithms + background job orchestration |
| `seed.py` | Reproducible dummy data for local development |
| `database.py` | Async engine, session factory, dependency injection |
| `config.py` | Pydantic-settings configuration with env var override |

### Database (`packages/db/schema.sql`)

Plain PostgreSQL. Core entities: `studies → datasets → (timepoints, samples, features, measurements, files)`. Modality extensions: `gene_features`, `expression_measurements`, `proteins`, `peptides`, `ptm_sites`, `ptm_measurements`. Job system: `jobs`, `job_inputs`, `job_outputs`, `job_params`, `job_logs`.

### Frontend (`apps/web`)

Next.js 14 App Router with the following pattern:
- **Server components** fetch data using `API_INTERNAL_URL` (Docker-internal DNS)
- **Client components** render TanStack Table-backed data tables
- **Next.js API routes** under `src/app/api/` proxy browser requests to the backend

### Shared UI (`packages/ui`)

Reusable `"use client"` components: `DataTable`, `RecordTabs`, `MatrixView`, `JobForm`, `JobStatus`, `BrowseShell`.

---

## Core Data Model

```
studies
  └── datasets (modality: rna_seq | ptm | time_series | alignment)
        ├── timepoints
        ├── samples  (→ timepoint)
        │     └── measurements (→ feature, → timepoint)
        ├── features (feature_type: gene | protein | peptide | ptm_site | ...)
        ├── files
        └── jobs
              ├── job_inputs / job_outputs
              ├── job_params
              └── job_logs
```

Modality-specific sub-tables extend `features`:

| Modality | Feature table | Measurement table |
|----------|--------------|-------------------|
| RNA-seq  | `gene_features` | `expression_measurements` |
| PTM      | `proteins`, `peptides`, `ptm_sites` | `ptm_measurements` |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/studies` | List studies (cursor pagination) |
| GET | `/datasets?study_id=` | List datasets |
| GET | `/samples?dataset_id=` | List samples with timepoint |
| GET | `/features?dataset_id=&feature_type=` | List features |
| GET | `/measurements?sample_id=&feature_id=` | List measurements |
| GET | `/datasets/{id}/matrix` | Matrix preview (samples × features) |
| POST | `/jobs` | Submit alignment job |
| GET | `/jobs/{id}` | Get job detail with logs |
| POST | `/search` | Search samples + features by term |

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

> **Schema initialisation**: `packages/db/schema.sql` is automatically applied by
> PostgreSQL on first start via the `docker-entrypoint-initdb.d` mount.
> No manual schema step is needed.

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

# Install dependencies:
pip install -r requirements.txt

#cat > .env.example <<EOF
#STORAGE_DIR=./storage
#DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/bioinfo
#EOF 

# Configure database (copy and edit as needed):
cp .env.example .env  # or set DATABASE_URL directly

# Start the API:
uvicorn main:app --reload

# Seed the database:
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/bioinfo python seed.py

# For stopping the API:
# (Ctrl-C in the terminal window)
# (Ctrl-C in the Docker container)
# (docker compose down)
# (docker compose rm -f)
# (docker volume prune)

# Connect to your local postgres instance
psql -U postgres

# Inside the psql prompt, run:
DROP DATABASE bioinfo;
CREATE DATABASE bioinfo;
\q 


```

### Run frontend outside Docker

```bash
cd apps/web

# Install dependencies:
npm install

## Create a .env.local file:
#cat > .env.local <<EOF
#API_INTERNAL_URL=http://localhost:8000
#NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
#EOF

# Start the dev server:
npm run dev
```

### Run tests

```bash
cd apps/api
pip install -r requirements.txt
pytest
```

### Lint the backend

```bash
cd apps/api
ruff check .
```

---

## Environment Variables

### Backend (`apps/api`)

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/bioinfo` | Async PostgreSQL URL |
| `STORAGE_DIR` | `./storage` | Local storage path for job output files |
| `S3_ENDPOINT_URL` | — | Optional MinIO/S3 endpoint |
| `S3_ACCESS_KEY_ID` | — | S3 access key |
| `S3_SECRET_ACCESS_KEY` | — | S3 secret key |
| `S3_BUCKET_NAME` | — | S3 bucket |

### Frontend (`apps/web`)

| Variable | Used by | Description |
|----------|---------|-------------|
| `API_INTERNAL_URL` | Server components, API proxy routes | Backend URL reachable from the Next.js server process. Use Docker-internal DNS (`http://api:8000`) in Docker, `http://localhost:8000` otherwise. |
| `NEXT_PUBLIC_API_BASE_URL` | Client-side browser code | Backend URL reachable from the browser. Must be a host-visible URL (`http://localhost:8000` in local dev). |

> **Note:** Browser components do **not** call the backend directly. They route through Next.js API proxy routes (`/api/jobs`, `/api/jobs/[id]`, `/api/matrix-proxy`) which use `API_INTERNAL_URL` internally.

---

## Matrix Preview

The dataset detail page shows a live matrix of measurements (samples × features).

**Flow:**
1. `MatrixClient` (browser) fetches `/api/matrix-proxy?datasetId=<id>`
2. The Next.js API route `/api/matrix-proxy/route.ts` proxies to `GET /datasets/{id}/matrix`
3. The backend aggregates measurements into a `{rows, samples, summary}` response
4. The matrix is rendered as an HTML table with per-cell numeric values

---

## Job System

Alignment jobs run as FastAPI background tasks.

**Flow:**
1. User submits a job via `JobForm` → `POST /api/jobs` (Next.js proxy) → `POST /jobs` (backend)
2. Backend creates a `Job` record (status: `queued`) and schedules `run_alignment_job` as a background task
3. Background task opens its **own** database session (safe after request session closes)
4. Task runs the algorithm, writes result to `STORAGE_DIR/jobs/`, updates job status to `completed`
5. `JobStatus` polls `GET /api/jobs/{id}` (Next.js proxy) until status is terminal

Supported job types: `global_alignment` (Needleman–Wunsch), `local_alignment` (Smith–Waterman), `lcs` (Longest Common Subsequence).

---

## Troubleshooting

### `docker compose` vs `docker-compose`

Use `docker compose` (plugin) not `docker-compose` (standalone). The standalone tool is no longer maintained.

### API not reachable from frontend

- **Server components / API proxy routes**: Use `API_INTERNAL_URL=http://api:8000` (Docker internal)
- **Browser-side fetches**: Route through `/api/*` Next.js proxy routes — never call `http://api:8000` from the browser

### Schema / seed failures

The `seed.py` script splits `schema.sql` on `;` and executes each statement individually because asyncpg does not accept multi-statement prepared queries. Table creation order in `schema.sql` matches foreign key dependencies.

### Pydantic v2 migration

All schemas use `model_config = {"from_attributes": True}` instead of the v1 `orm_mode = True`. Use `model_validate(obj)` (not `from_orm(obj)`).

### Async ORM lazy loading

Never access SQLAlchemy lazy relationships inside an async context without eager loading. Use `selectinload(Model.relation)` in `select()` statements when relationship data is needed for serialization.

---

## Extension Patterns

See `apps/api/templates/` and `apps/web/src/templates/` for ready-to-copy scaffolding.
