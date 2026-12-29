#!/usr/bin/env bash
# docker_interactive.sh – drop into an interactive shell inside a running container.
# Falls back from bash to sh for alpine-based images (web/minio) that don't ship bash.
#
# Usage:
#   ./docker_interactive.sh api       → shell inside the 'api' container
#   ./docker_interactive.sh postgres  → psql shell inside the 'db' container
#   ./docker_interactive.sh web       → shell inside the 'web' container
#   ./docker_interactive.sh db        → shell inside the 'db' container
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
DB_SERVICE="${DB_SERVICE:-db}"
DB_USER="${DB_USER:-postgres}"
DB_NAME="${DB_NAME:-studybase_db}"

# ---------------------------------------------------------------------------
# Argument validation
# ---------------------------------------------------------------------------
if [[ $# -lt 1 ]]; then
  error "Usage: $0 <service>"
  echo ""
  echo "  Available services:"
  echo "    api       – shell in the FastAPI container"
  echo "    web       – shell in the Next.js container (alpine; uses sh if bash is absent)"
  echo "    db        – shell in the PostgreSQL container"
  echo "    postgres  – psql prompt in the PostgreSQL container"
  echo "    minio     – shell in the MinIO container (alpine; uses sh if bash is absent)"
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
    info "Opening shell in '${DB_SERVICE}' container …"
    docker compose -f "${COMPOSE_FILE}" exec "${DB_SERVICE}" bash || \
      docker compose -f "${COMPOSE_FILE}" exec "${DB_SERVICE}" sh
    ;;
  api|web|minio)
    info "Opening shell in '${SERVICE}' container …"
    docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" bash || \
      docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" sh
    ;;
  *)
    warn "Unknown service '${SERVICE}'. Attempting to open shell anyway …"
    docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" bash || \
      docker compose -f "${COMPOSE_FILE}" exec "${SERVICE}" sh
    ;;
esac
