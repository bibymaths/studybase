# BioMedPlatform

<div align="center">
  <em>Manifest-driven standardization, normalization, and digitization of multi-omics time-series data into analysis-ready datasets.</em>
</div>

---

## What is BioMedPlatform?

**BioMedPlatform** is an open standardization, normalization, and digitization layer for multi-omics time-series data. It is built for life-science teams and computational modelers who need to:

- **Standardize** heterogeneous omics data (RNA-seq, PTM, time-series) through a manifest-driven ingestion pipeline that enforces structural consistency and modality-specific constraints.
- **Normalize** quantitative values with explicit units and measurement types across datasets, producing a unified feature–sample–measurement schema.
- **Integrate** ontology-controlled metadata (organism, disease, tissue, cell type) into every study record, ensuring machine-readable biological context.

The output is a set of **analysis-ready datasets** suitable for direct consumption by ODE/PDE solvers, machine-learning and deep-learning pipelines, and statistical frameworks — without ad-hoc reformatting.

### Core Capabilities

| Capability | Details |
|---|---|
| 📐 **Manifest-driven ingestion** | Every dataset is validated against a Pydantic schema (`study_manifest.json`) that enforces modality-specific fields, accession requirements, and feature type coherence before any database write. |
| 🧬 **Unified multi-omics schema** | RNA-seq, PTM, and time-series data share a single feature–sample–measurement relational model, enabling cross-modality integration for modeling tasks. |
| 🏷️ **Ontology-integrated metadata** | Structured JSONB ontology annotations (NCBI Taxonomy, disease, tissue, cell type) with completeness scoring and post-ingest curation. |
| 📈 **Time-series as first-class modality** | Explicit temporal metadata (timepoints, time units, ordered labels) supports trajectory-based analysis and modeling without reconstructing temporal structure from unstructured annotations. |
| 🔬 **Provenance and versioning** | Every dataset version is tracked with `version`, `version_tag`, `is_archived`, and `previous_version_id` fields. Audit logs capture every INSERT, UPDATE, and soft-DELETE. |

Secondary capabilities — full-text search, cross-study feature trajectory retrieval, browser-based matrix visualization, and a REST API — are built on top of this standardized data layer.

---

## Quick Start

### 1. Clone and configure

```bash
git clone https://github.com/bibymaths/platform-dev.git
cd platform-dev
cp apps/api/.env.example apps/api/.env   # fill in DATABASE_URL, ADMIN_API_KEY, etc.
```

### 2. Start the full stack

```bash
docker compose -f infra/docker-compose.yml up --build
```

This starts:

- **PostgreSQL** — schema applied by the API's migrations at start-up
- **FastAPI** — available at `http://localhost:8000`
- **Next.js** — available at `http://localhost:3000`

### 3. Explore the interactive API docs

Open `http://localhost:8000/docs` for the auto-generated **Swagger UI**, or `http://localhost:8000/redoc` for **ReDoc**.

### 4. Ingest your first study

The ingestion script connects **directly to the database** using the `DATABASE_URL` environment variable and expects a path to a directory containing `study_manifest.json`:

```bash
export DATABASE_URL="postgresql+asyncpg://user:pass@localhost/biomedplatform"
python apps/api/scripts/ingest_study.py /path/to/study_directory
```

See the [Data Ingestion Guide](data-ingestion.md) for the full manifest format and validation rules.

---

## Architecture Overview

```mermaid
graph TD
    A[Next.js Frontend<br/>apps/web] -->|REST / Proxy| B[FastAPI Backend<br/>apps/api]
    B --> C[(PostgreSQL<br/>packages/db)]
    B --> D[Admin / Curation<br/>endpoints]
    D --> C
    E[ingest_study.py] -->|Direct DB write| C
    B --> F[GitHub Pages<br/>docs site]
```

For a deeper dive, see the [Platform Architecture](architecture.md) page.

---

## Project Layout

```
platform-dev/
├── apps/
│   ├── api/          # FastAPI backend (Python)
│   │   ├── main.py      # app set-up
│   │   ├── routers/     # endpoints, one module per area
│   │   ├── deps.py      # pagination, admin check
│   │   ├── models.py    # SQLAlchemy ORM models
│   │   ├── schemas.py   # Pydantic response/request schemas
│   │   └── scripts/     # CLI ingestion helpers
│   └── web/          # Next.js frontend (TypeScript)
├── packages/
│   ├── db/           # schema.sql (generated from the migrations)
│   └── ui/           # Shared React component library
├── infra/
│   └── docker-compose.yml
└── docs/             # This documentation site (Zensical)
```

---

## Contributing

Pull requests are welcome! Please open an issue first to discuss significant changes.

!!! tip "Developer setup"
    Install the docs dependencies and preview the site locally with:
    ```bash
    pip install -r requirements-docs.txt -e apps/api
    zensical serve
    ```
