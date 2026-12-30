# Development

How the code is laid out, how to work on it, and the patterns it follows.
The rules every change follows are in `AGENTS.md` and `CONTRIBUTING.md`.

## Layout

```text
apps/
  api/                FastAPI backend (Python 3.12+)
    main.py           app set-up: settings check, migrations, routers
    routers/          endpoints, one module per area
    auth.py, deps.py  login, roles, pagination
    models.py         core tables (SQLAlchemy); alembic/ the migrations
    packkit.py        the pack registry; packs/ the built-in packs
    manifest_schema.py  the study manifest (core + pack rules)
    storage.py        local / S3 storage
    scripts/          ingest, delete, metadata, storage audit, backup, users
  web/                Next.js 14 App Router frontend
packages/
  ui/                 shared React components (@studybase/ui, npm workspace)
  db/schema.sql       generated from the migrations (reference only)
infra/                .env.example, docker-compose.yml, docker/ scripts
scripts/              init_project.py (template only)
docs/                 this site
```

## Working locally

```bash
cd apps/api
uv sync --extra dev                 # or: pip install -e ".[dev]"
uv run uvicorn main:app --reload    # http://localhost:8000 (docs at /docs)
uv run python seed.py               # example studies for the packs switched on
```

```bash
npm ci                              # from the repository root
npm run dev                         # http://localhost:3000
```

The web app reaches the API at `API_INTERNAL_URL` (default
`http://localhost:8000`, set in `infra/.env`). Browser code never calls the
API directly: it goes through the proxy routes under `apps/web/src/app/api/`.

### Checks

```bash
cd apps/api
uv run pytest -q                    # SQLite, all packs
PACKS=none uv run pytest -q         # the core alone
TEST_DATABASE_URL=postgresql+asyncpg://user:pass@host/db uv run pytest -q   # PostgreSQL
uv run ruff check . && uv run ruff format --check .
cd ../.. && npm run lint && npm run typecheck && npm run build
```

## Data model

```text
studies  (ontology, accessions: JSON)
  └── datasets  (modality from the core or a pack; versions)
        ├── timepoints
        ├── samples   (→ timepoint)
        │     └── measurements  (→ feature, → timepoint; value, unit, type)
        ├── features  (feature_type: custom, or a pack's: gene, ptm_site, ...)
        └── files     (storage keys)
```

Packs add tables that hang off features or samples (for example
`gene_features`, `ptm_sites`, `cell_annotations`); see [Packs](packs.md).
Users and the audit log are core tables. The models are the one source of
the schema; Alembic migrations build it on SQLite and PostgreSQL.

## Matrix preview

The dataset page shows samples × features:

1. `MatrixClient` (browser) fetches `/api/matrix-proxy?datasetId=<id>`.
2. The proxy route calls `GET /datasets/{id}/matrix`.
3. The API returns `{rows, samples, summary}`; missing values stay `null`.
4. The page renders it as a table.

## Extension patterns

Ready-to-copy scaffolding is in `apps/api/templates/` and
`apps/web/src/templates/`. A new data type is a pack: follow
[Packs](packs.md).

## Troubleshooting

**`docker compose` vs `docker-compose`.** Use the `docker compose` plugin; the
standalone `docker-compose` is no longer maintained.

**The web app cannot reach the API.** Server code and proxy routes use
`API_INTERNAL_URL` (`http://api:8000` inside Compose, `http://localhost:8000`
otherwise). Browser code goes through `/api/*` proxy routes only.

**Schema or seed failures.** `seed.py` runs the migrations first. A database
built from the old `schema.sql` must be stamped once:
`python db_migrate.py stamp rnaseq_0001 ptm_0001`.

**401 or 403 from writes.** Writes need a login with the right role; see
[Deployment](deployment.md#authentication).

**Pydantic v2.** Schemas use `model_config = {"from_attributes": True}` and
`model_validate(obj)` (not `orm_mode` / `from_orm`).

**Async ORM lazy loading.** Never touch a lazy relationship in async code;
load it with `selectinload(Model.relation)` in the `select()`.
