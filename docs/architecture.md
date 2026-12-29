# Platform Architecture

This page describes the high-level design of Studybase, including its service boundaries, database schema design, and key architectural decisions.

---

## Service Map

```mermaid
graph LR
    subgraph Client
        W[Next.js Web App<br/>apps/web]
    end

    subgraph API Layer
        F[FastAPI<br/>apps/api/main.py + routers/]
        S[Schemas<br/>apps/api/schemas.py]
        M[ORM Models<br/>apps/api/models.py]
    end

    subgraph Storage
        PG[(PostgreSQL)]
    end

    subgraph Admin
        CU[Curator Dashboard<br/>/admin/curation]
        AK[Login and roles<br/>auth.require_role]
    end

    W -->|HTTP / Next.js proxy| F
    F --> S
    F --> M
    M -->|SQLAlchemy async| PG
    CU -->|PATCH /admin/studies/:id/ontology| F
    F --> AK
```

---

## Database Schema

All tables live in one database (SQLite by default, or PostgreSQL). The schema is defined by the models in `apps/api/models.py` and built by the Alembic migrations in `apps/api/alembic/versions`; `packages/db/schema.sql` is the generated PostgreSQL DDL, for reference.

### Core tables

| Table | Purpose |
|---|---|
| `studies` | Top-level study record with ontology, accession links, and FTS vector |
| `datasets` | Versioned dataset per study; supports modalities: `rna_seq`, `ptm`, `time_series` |
| `samples` | Individual biological samples, optionally linked to a timepoint |
| `features` | Named analyte (gene, protein, peptide, PTM site) measured in a dataset |
| `measurements` | Scalar `value` linking a sample × feature × timepoint triple |
| `timepoints` | Ordered time labels (e.g., `0h`, `4h`, `24h`) for time-series datasets |
| `files` | Raw/processed file references (path, type, checksum) |
| `audit_logs` | Automatic change-tracking populated by a PostgreSQL trigger |

### Dataset versioning

Each dataset revision is a new row. Lineage is captured via:

```
datasets.previous_version_id → datasets.id   (nullable FK)
datasets.is_archived BOOL
datasets.version INT
datasets.version_tag TEXT   (e.g. "v2")
```

A unique partial index (`idx_datasets_unique_previous_version`) ensures that at most one successor row exists per parent.

### Full-text search

`studies.search_vector` is a `TSVECTOR` column maintained by a PostgreSQL trigger (`trg_studies_search_vector`).  
A GIN index (`idx_studies_fts`) enables sub-millisecond `@@` queries.

---

## API Design Principles

1. **Async-first** — Every database call uses `SQLAlchemy` async sessions (`asyncpg` driver on PostgreSQL, `aiosqlite` for tests).
2. **Schema separation** — ORM models (`models.py`) are never returned directly; Pydantic schemas (`schemas.py`) form the API contract.
3. **Role checks** — Every mutating HTTP endpoint (`DELETE /studies|datasets|measurements/{id}`, `POST /datasets/{id}/new-version`, `PATCH /admin/…`) and `GET /audit-logs` require a bearer token with the curator or admin role (`auth.require_role`; see [Deployment](deployment.md#authentication)). Data ingestion is performed via the `apps/api/scripts/ingest_study.py` script, which connects directly to the database and does not use the HTTP API.
4. **Dialect portability** — Custom SQLAlchemy type variants (`_JSONB`, `_TSVECTOR`, `_PK_TYPE`) ensure the schema and test suite run on both PostgreSQL and SQLite.

---

## Frontend Architecture

The Next.js app (`apps/web`) communicates with the FastAPI backend through Next.js API route proxies:

| Next.js proxy route | FastAPI endpoint |
|---|---|
| `/api/search` | `GET /search` |
| `/api/search/autocomplete` | `GET /search/autocomplete` |
| `/api/matrix-proxy` | `GET /datasets/{id}/matrix` |
| `/api/features/trajectory` | `GET /features/trajectory` |
| `/api/files/[id]` | `GET /files/{id}` |
| `/api/admin/curation` | `GET /admin/curation` |
| `/api/admin/studies/[id]/ontology` | `PATCH /admin/studies/{id}/ontology` |
| `/api/admin/datasets/[id]/new-version` | `POST /datasets/{id}/new-version` |

Running jobs (pipelines, tools) is not part of this template: that is what its
sibling template, platform-template, does.

Key frontend components:

| Component | Description |
|---|---|
| `HeatmapCanvas.tsx` | Renders expression matrices on a single `<canvas>` with virtual scrolling and 500-feature progressive loading |
| `DatasetDistributionView.tsx` | Box-and-Whisker plots via Plotly.js (dynamic import, SSR disabled) |
| `CurationDashboard.tsx` | Admin curation table using React Query v4 + TanStack Table v8 with optimistic updates |
| `RecordTabs.tsx` | Lazy tab rendering (only the active tab is mounted) |

---

## Authentication & Authorization

| Scope | Mechanism |
|---|---|
| Read endpoints | Public (no authentication required) |
| Writes, curator / admin endpoints and `GET /audit-logs` | Login with roles viewer < curator < admin (`AUTH_MODE` jwt, single-user or none); bearer tokens (JWT); `ADMIN_API_KEY` as an admin service token. Every write adds an `audit_logs` row with the user. See [Deployment](deployment.md#authentication). |
| GitHub Pages deployment | GitHub Actions workflow (`docs.yml`): `zensical build --strict`, then `actions/upload-pages-artifact` and `actions/deploy-pages` (permissions `pages: write`, `id-token: write`); no `gh-pages` branch |

---

## Study Manifest Validation

Study manifests ingested via `ingest_study.py` are validated by `apps/api/manifest_schema.py`:

- `time_unit` is **required** for `modality == "time_series"`.
- `accessions` must include GEO/SRA keys for `rna_seq` and PRIDE/ProteomeXchange keys for `ptm`.
- `ncbi_taxon_id` in the ontology block must be an integer.
