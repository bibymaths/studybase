# Deployment

The platform runs in two ways:

| | Database | Files | Needs |
|---|---|---|---|
| **Without Docker** (default) | SQLite file `apps/api/data/app.db` | local directory `STORAGE_DIR` | Python 3.12+, Node.js 20+ |
| **With Docker Compose** | PostgreSQL container | Docker volume | Docker |

PostgreSQL also works without Docker: point `DATABASE_URL` at any server.
Neither setup needs root.

## Without Docker

### API

```bash
cd apps/api
python -m venv .venv && source .venv/bin/activate
pip install -e .            # or: uv sync
cp .env.example .env        # optional: every value has a default
uvicorn main:app --reload   # http://localhost:8000
```

On start-up the API applies the database migrations of the core and of the
enabled packs (`PACKS`, default `all`; see [Packs](packs.md)).
On a fresh clone this creates `data/app.db`; uploaded files go to `./storage`.
Both paths are relative to the directory the API runs in.

Optional:

```bash
python seed.py                           # five example studies
export ADMIN_API_KEY=change-me           # needed for writes, /admin/*, /audit-logs
```

### Web app

```bash
npm ci                                   # from the repository root (npm workspaces)
cd apps/web
printf 'API_INTERNAL_URL=http://localhost:8000\nNEXT_PUBLIC_API_BASE_URL=http://localhost:8000\n' > .env.local
npm run dev                              # http://localhost:3000
# production: npm run build && npm run start
```

### PostgreSQL without Docker

```bash
pip install -e ".[postgres]"             # adds the asyncpg driver
export DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname
python db_migrate.py                     # migrate; or let the API do it at start-up
```

## With Docker Compose

```bash
cd infra
docker compose up --build -d             # PostgreSQL, API, web
docker compose exec api python seed.py   # optional example data
docker compose --profile s3 up -d        # also start MinIO (not used by any code yet)
```

The API container applies the migrations when it starts, as above.

## Schema migrations

The models are the one source of the schema: `apps/api/models.py` for the
core, `apps/api/packs/<name>/models.py` for each pack. Alembic migrations build
and upgrade databases on both backends: `apps/api/alembic/versions` for the
core (branch `core`), `apps/api/packs/<name>/migrations` for each pack (a branch
named after the pack). Switching a pack off leaves its tables in place. `packages/db/schema.sql` is the PostgreSQL DDL generated from them,
for reading only; the test suite fails when it is out of date.

```bash
cd apps/api
python db_migrate.py                                  # core + enabled packs
python db_migrate.py current                          # show the database's revision
python db_migrate.py revision --autogenerate -m "..." --head core@head  # core change
python db_migrate.py revision --autogenerate -m "..." --head rnaseq@head  # a pack's
python scripts/dump_schema.py                         # then regenerate schema.sql
```

Set `AUTO_MIGRATE=false` to stop the API from migrating at start-up, for
example when migrations are applied as a separate deployment step.

### Databases created before migrations existed

A PostgreSQL database created from the old `packages/db/schema.sql` already has
the baseline schema of the core and of the RNA-seq and PTM packs. Mark it once,
then upgrade (the pack revisions imply the core baseline):

```bash
python db_migrate.py stamp rnaseq_0001 ptm_0001
python db_migrate.py
```

## Backups

- **SQLite:** copy the database safely while the API runs with
  `sqlite3 data/app.db ".backup backup.db"`, and copy `STORAGE_DIR`.
- **PostgreSQL:** `pg_dump`, and copy `STORAGE_DIR` (or the `api_storage`
  volume in Docker).

## Search on the two backends

Study search matches whole words after stemming on both backends (PostgreSQL
`tsvector`, SQLite FTS5 with the Porter stemmer), and every word of the query
must appear. Results with a text query are ranked by relevance (`ts_rank` on
PostgreSQL, BM25 on SQLite); the scores are comparable within one backend only. One difference: PostgreSQL ignores English stop words ("the",
"of") in the query, SQLite does not.
