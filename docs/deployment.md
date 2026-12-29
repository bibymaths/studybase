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
cp ../../infra/.env.example ../../infra/.env   # optional: every value has a default
uvicorn main:app --reload   # http://localhost:8000
```

On start-up the API applies the database migrations of the core and of the
enabled packs (`PACKS`, default `all`; see [Packs](packs.md)).
On a fresh clone this creates `data/app.db`; uploaded files go to `./storage`.
Both paths are relative to the directory the API runs in.

Optional:

```bash
python seed.py                           # five example studies
export ADMIN_API_KEY=change-me           # needed for writes, /admin/*, /audit-logs (or set it in infra/.env)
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

## Configuration

Every setting comes from the environment or a `.env` file; `infra/.env.example`
lists and explains them all (database, storage, packs, admin key, CORS origins,
the QC threshold, the project name, where the web app reaches the API). Copy it
to `infra/.env`: the API reads it (and then `apps/api/.env`, which wins), the
web app reads it, and Docker Compose passes it to both.

With `ENVIRONMENT=production` the API refuses to start, with a message naming
what is missing, until `ADMIN_API_KEY` is set (32 characters or more) and
`CORS_ORIGINS` is not `*`.

## Storage

Ingest copies each study's files into storage under `studies/<study id>/`,
with their MD5 checksum (a file whose declared `checksum_md5` differs is
refused); `GET /files/{id}` streams them back. `STORAGE_BACKEND` chooses where:

| Backend | Settings | Needs |
|---|---|---|
| `local` (default) | `STORAGE_DIR` | nothing |
| `s3` | `S3_BUCKET_NAME`, and `S3_ENDPOINT_URL` for MinIO (credentials: `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, or the usual AWS settings), optional `S3_REGION`, `S3_PREFIX` | `pip install -e ".[s3]"` |

`python apps/api/scripts/audit_storage.py` compares the file records with the
storage: a dry run by default, `--clean-orphans` deletes objects no record
refers to, after asking. File records from before this storage layer hold an
absolute path; they keep working on local storage and are never rewritten.

## Authentication

`AUTH_MODE` chooses who may write (the same modes and roles as platform-template):

| Mode | Who logs in | Use |
|---|---|---|
| `jwt` (default) | users in the `users` table, with passwords; `POST /auth/login` returns a token | shared deployments |
| `single-user` | one admin, `ADMIN_USERNAME` / `ADMIN_PASSWORD` | one maintainer |
| `none` | nobody: requests from this machine are trusted as admin, others refused | local work only; refused in production |

Roles: **viewer** < **curator** (curation dashboard, ontology edits, new dataset
versions, audit log) < **admin** (deletes, users). Reading the catalogue needs
no login. Every write records the user in the audit log.

- **First admin** (jwt): set `ADMIN_USERNAME` and `ADMIN_PASSWORD`, and the API
  creates that admin at start-up if missing; or run
  `python apps/api/scripts/create_user.py --username ada --role admin`.
- **More users:** `POST /admin/users` (admin), or the script above.
- **Tokens** are signed with `JWT_SECRET` (required in production) and last
  `JWT_EXPIRE_MINUTES`. The web app keeps the token in an httpOnly cookie.
- **Scripts and automation:** `ADMIN_API_KEY` is a service token with the
  admin role in every mode (`Authorization: Bearer <key>`).

## Backups and maintenance

Without Docker, on the configured database (SQLite or PostgreSQL):

```bash
cd apps/api
python scripts/backup_db.py            # SQLite: online backup; PostgreSQL: pg_dump (custom format)
python scripts/optimize_db.py          # VACUUM and ANALYZE
```

With Docker Compose: `./infra/docker/backup.sh` and `./infra/docker/optimize_db.sh`.
Back up `STORAGE_DIR` (or the `api_storage` volume) as well.

## Search on the two backends

Study search matches whole words after stemming on both backends (PostgreSQL
`tsvector`, SQLite FTS5 with the Porter stemmer), and every word of the query
must appear. Results with a text query are ranked by relevance (`ts_rank` on
PostgreSQL, BM25 on SQLite); the scores are comparable within one backend only. One difference: PostgreSQL ignores English stop words ("the",
"of") in the query, SQLite does not.
