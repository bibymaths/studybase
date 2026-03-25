# BioMedPlatform

<div align="center">
  <em>High-provenance multi-omics curation &amp; time-series analysis — zero-compute visualization.</em>
</div>

---

## What is BioMedPlatform?

**BioMedPlatform** is an open, API-first data platform built for life-science teams that need to:

- **Curate** multi-omics datasets (RNA-seq, PTM, time-series) with full provenance and ontology traceability.
- **Analyse** time-series molecular data with control-normalized expression trajectories across studies.
- **Visualize** large expression matrices and distribution plots directly in the browser — *without* any server-side compute.

### Key Value Propositions

| Capability | Details |
|---|---|
| 🔬 **High-provenance curation** | Every dataset version is tracked with `version`, `version_tag`, `is_archived`, and `previous_version_id` fields. Audit logs capture every INSERT, UPDATE, and soft-DELETE. |
| 📈 **Time-series analysis** | First-class support for `time_series` modality datasets. Control-normalized trajectories computed via `/features/trajectory`. |
| ⚡ **Zero-compute visualization** | Expression matrices are streamed to a `<canvas>` element and rendered client-side with virtual scrolling. No server-side rendering of plots is required. |
| 🧬 **Multi-omics ready** | Supports RNA-seq gene expression (`rna_seq`), post-translational modifications (`ptm`), and time-series molecular data (`time_series`) in a single unified schema. |
| 🔍 **Full-text & ontology search** | Studies are indexed with PostgreSQL `tsvector` and a `JSONB` ontology column, enabling rich faceted search. |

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

- **PostgreSQL** — schema auto-applied from `packages/db/schema.sql`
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
│   │   ├── main.py
│   │   ├── models.py    # SQLAlchemy ORM models
│   │   ├── schemas.py   # Pydantic response/request schemas
│   │   └── scripts/     # CLI ingestion helpers
│   └── web/          # Next.js frontend (TypeScript)
├── packages/
│   ├── db/           # schema.sql + migrations
│   └── ui/           # Shared React component library
├── infra/
│   └── docker-compose.yml
└── docs/             # This documentation site (MkDocs)
```

---

## Contributing

Pull requests are welcome! Please open an issue first to discuss significant changes.

!!! tip "Developer setup"
    Install the docs dependencies and preview the site locally with:
    ```bash
    pip install mkdocs-material mkdocstrings[python]
    mkdocs serve
    ```
