#!/usr/bin/env bash
# deploy.sh – CI/CD-equivalent deployment script.
# Pulls the latest main branch, rebuilds Docker images, waits for the database
# to be ready, and restarts containers in detached mode.
# NOTE: seed.py is a local-development seeding tool, NOT a migration script.
# Replace the schema-init step below with your real migration command when
# adopting a migration framework (e.g. Alembic).
set -euo pipefail

# Paths below are relative to the repository root.
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
COMPOSE_FILE="${COMPOSE_FILE:-infra/docker-compose.yml}"
GIT_BRANCH="${GIT_BRANCH:-main}"
DB_SERVICE="${DB_SERVICE:-db}"
DB_USER="${DB_USER:-postgres}"
DB_NAME="${DB_NAME:-studybase_db}"

# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

if ! command -v git &>/dev/null; then
  error "git is not installed or not in PATH."
  exit 1
fi

# ---------------------------------------------------------------------------
# Step 1 – Pull latest code
# ---------------------------------------------------------------------------
info "=== Step 1/5: Pulling latest code from origin/${GIT_BRANCH} ==="
git fetch origin
git checkout "${GIT_BRANCH}"
git pull origin "${GIT_BRANCH}"
info "Repository is up to date."

# ---------------------------------------------------------------------------
# Step 2 – Build updated Docker images
# ---------------------------------------------------------------------------
info "=== Step 2/5: Rebuilding Docker images ==="
docker compose -f "${COMPOSE_FILE}" build
info "Images built successfully."

# ---------------------------------------------------------------------------
# Step 3 – Bring the stack up (detached)
# ---------------------------------------------------------------------------
info "=== Step 3/5: Starting containers in detached mode ==="
docker compose -f "${COMPOSE_FILE}" up -d
info "Containers started."

# ---------------------------------------------------------------------------
# Step 4 – Wait for database readiness, then initialise schema (first run only)
# ---------------------------------------------------------------------------
info "=== Step 4/5: Waiting for the database to be ready ==="

DB_READY_TIMEOUT="${DB_READY_TIMEOUT:-60}"      # seconds to wait
DB_READY_INTERVAL="${DB_READY_INTERVAL:-3}"     # seconds between retries
start_time="$(date +%s)"

while true; do
  if docker compose -f "${COMPOSE_FILE}" exec -T "${DB_SERVICE}" \
       pg_isready -U "${DB_USER}" -d "${DB_NAME}" &>/dev/null; then
    info "Database is ready."
    break
  fi

  now="$(date +%s)"
  elapsed=$(( now - start_time ))
  if (( elapsed >= DB_READY_TIMEOUT )); then
    error "Database did not become ready within ${DB_READY_TIMEOUT}s. Aborting deployment."
    exit 1
  fi

  warn "Database not ready yet; retrying in ${DB_READY_INTERVAL}s (elapsed: ${elapsed}s) …"
  sleep "${DB_READY_INTERVAL}"
done

# Schema: the API container applies the Alembic migrations when it starts
# (AUTO_MIGRATE=true, the default).  A database built from the old schema.sql
# must be stamped once instead:  docker compose exec api python db_migrate.py stamp rnaseq_0001 ptm_0001
info "Schema is brought up to date by the API at start-up (core and enabled packs)."

# ---------------------------------------------------------------------------
# Step 5 – Health check
# ---------------------------------------------------------------------------
info "=== Step 5/5: Running health check ==="
sleep 2
if docker compose -f "${COMPOSE_FILE}" ps | grep -q "Exit"; then
  error "One or more containers exited unexpectedly after deployment. Run 'docker compose -f ${COMPOSE_FILE} logs' to investigate."
  exit 1
fi

info "Deployment complete. All containers are running."
docker compose -f "${COMPOSE_FILE}" ps
