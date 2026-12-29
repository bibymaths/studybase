#!/usr/bin/env bash
# backup.sh – dump the PostgreSQL database to a compressed .sql.gz archive
# tagged with the current UTC timestamp, written into the backups/ directory.
set -euo pipefail

# Paths below are relative to the repository root.
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Colour

info()    { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*" >&2; }

# ---------------------------------------------------------------------------
# Configuration – override via environment variables if needed
# ---------------------------------------------------------------------------
COMPOSE_FILE="${COMPOSE_FILE:-infra/docker-compose.yml}"
DB_SERVICE="${DB_SERVICE:-db}"
DB_NAME="${DB_NAME:-studybase_db}"
DB_USER="${DB_USER:-postgres}"
BACKUP_DIR="${BACKUP_DIR:-backups}"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${BACKUP_DIR}/backup_${TIMESTAMP}.sql.gz"

# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

mkdir -p "${BACKUP_DIR}"

# ---------------------------------------------------------------------------
# Verify the database container is running
# ---------------------------------------------------------------------------
DB_CONTAINER="$(docker compose -f "${COMPOSE_FILE}" ps -q "${DB_SERVICE}" 2>/dev/null || true)"
if [[ -z "${DB_CONTAINER}" ]]; then
  error "The '${DB_SERVICE}' container is not running. Start the stack first."
  exit 1
fi

info "Starting backup of database '${DB_NAME}' (user: ${DB_USER}) …"
info "Output → ${BACKUP_FILE}"

# ---------------------------------------------------------------------------
# Run pg_dump inside the container and pipe through gzip on the host
# ---------------------------------------------------------------------------
if docker compose -f "${COMPOSE_FILE}" exec -T "${DB_SERVICE}" \
    pg_dump -U "${DB_USER}" "${DB_NAME}" | gzip > "${BACKUP_FILE}"; then
  info "Backup completed successfully: ${BACKUP_FILE}"
  info "Archive size: $(du -sh "${BACKUP_FILE}" | cut -f1)"
else
  error "pg_dump failed. Removing partial file."
  rm -f "${BACKUP_FILE}"
  exit 1
fi
