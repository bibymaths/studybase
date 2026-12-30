# Operations

Day-to-day running of a deployment: backups, maintenance, the data-lifecycle
scripts, and the Docker helper scripts. Every setting is in
`infra/.env.example`; see [Deployment](deployment.md) for configuration,
authentication and storage.

## Without Docker

Run these from `apps/api` against the configured database and storage
(`DATABASE_URL`, `STORAGE_BACKEND`, read from `infra/.env` like the API):

| Command | What it does |
|---|---|
| `python scripts/backup_db.py [OUTPUT]` | SQLite online backup, or `pg_dump --format=custom`; never overwrites |
| `python scripts/optimize_db.py` | `VACUUM` and `ANALYZE` |
| `python scripts/create_user.py --username ada --role curator` | add a user (`AUTH_MODE=jwt`); the password is asked for |
| `python scripts/ingest_study.py STUDY_DIR` | validate and ingest a study ([ingestion guide](data-ingestion.md)) |
| `python scripts/update_metadata.py STUDY_ID --manifest PATH` | update a study's title, description and ontology from a re-validated manifest; never touches measurements |
| `python scripts/delete_study.py STUDY_ID` | delete a study, its datasets, measurements and stored files (asks you to type the id) |
| `python scripts/audit_storage.py [--clean-orphans]` | compare file records with the storage; a dry run unless `--clean-orphans` (asks before deleting) |

Back up the storage too: `STORAGE_DIR`, or the S3 bucket.

## Docker scripts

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

Inside the API container the same Python scripts are at `/app/scripts/`, for
example `./infra/docker/docker_interactive.sh api`, then
`python /app/scripts/audit_storage.py`. See the [admin workflow](ADMIN_WORKFLOW.md)
for a day-by-day guide.
