#!/usr/bin/env bash
# docker_interactive.sh – drop into an interactive shell inside a running container.
#
# Usage:
#   ./docker_interactive.sh api       → bash shell inside the 'api' container
#   ./docker_interactive.sh postgres  → psql shell inside the 'db' container
#   ./docker_interactive.sh web       → bash shell inside the 'web' container
#   ./docker_interactive.sh db        → bash shell inside the 'db' container
set -euo pipefail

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
DB_SERVICE="${DB_SERVICE:-db}"
DB_USER="${DB_USER:-postgres}"
DB_NAME="${DB_NAME:-bioinfo}"

# ---------------------------------------------------------------------------
# Argument validation
# ---------------------------------------------------------------------------
if [[ $# -lt 1 ]]; then
  error "Usage: $0 <service>"
  echo ""
  echo "  Available services:"
  echo "    api       – bash shell in the FastAPI container"
  echo "    web       – bash shell in the Next.js container"
  echo "    db        – bash shell in the PostgreSQL container"
  echo "    postgres  – psql prompt in the PostgreSQL container"
  echo "    minio     – bash shell in the MinIO container"
  exit 1
fi

SERVICE="$1"

# ---------------------------------------------------------------------------
# Pre-flight check
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------
case "${SERVICE}" in
  postgres)
    info "Opening psql shell in '${DB_SERVICE}' container (user: ${DB_USER}, db: ${DB_NAME}) …"
    docker compose -f "${COMPOSE_FILE}" exec "${DB_SERVICE}" \
      psql -U "${DB_USER}" -d "${DB_NAME}"
    ;;
  db)
    info "Opening bash shell in '${DB_SERVICE}' container …"
    docker compose -f "${COMPOSE_FILE}" exec "${DB_SERVICE}" bash
    ;;
  api|web|minio)
    info "Opening bash shell in '${SERVICE}' container …"
    docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" bash
    ;;
  *)
    warn "Unknown service '${SERVICE}'. Attempting to open bash shell anyway …"
    docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" bash
    ;;
esac
