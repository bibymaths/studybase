#!/usr/bin/env bash
# docker_seed.sh – seed the database with dummy data via the running API container.
#
# Runs seed.py inside the api container, which:
#   1. Brings the schema up to date (alembic upgrade head)
#   2. Inserts 5 dummy studies (RNA-seq, time-series, PTM, multi-omics)
#
# The stack must already be running before calling this script.
# Start it first with: ./docker_up.sh
#
# Usage:
#   ./docker_seed.sh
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
API_SERVICE="api"

# ---------------------------------------------------------------------------
# Pre-flight checks
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

# Check the api container is running before attempting to exec into it.
if ! docker compose -f "${COMPOSE_FILE}" ps --status running "${API_SERVICE}" \
     | grep -q "${API_SERVICE}"; then
  error "The '${API_SERVICE}' container is not running."
  error "Start the stack first with: ./docker_up.sh"
  exit 1
fi

# ---------------------------------------------------------------------------
# Wait for the API to be ready (polls /health up to 30 times, 2 s apart)
# ---------------------------------------------------------------------------
info "Waiting for the API to become ready …"
MAX_RETRIES=30
RETRY_INTERVAL=2
ATTEMPT=0

until docker compose -f "${COMPOSE_FILE}" exec -T "${API_SERVICE}" \
      python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" \
      &>/dev/null; do
  ATTEMPT=$(( ATTEMPT + 1 ))
  if [ "${ATTEMPT}" -ge "${MAX_RETRIES}" ]; then
    error "API did not become healthy after $(( MAX_RETRIES * RETRY_INTERVAL ))s. Aborting."
    error "Check API logs with: ./docker_logs.sh api"
    exit 1
  fi
  warn "  API not ready yet (attempt ${ATTEMPT}/${MAX_RETRIES}) – retrying in ${RETRY_INTERVAL}s …"
  sleep "${RETRY_INTERVAL}"
done

info "API is healthy."

# ---------------------------------------------------------------------------
# Run the seed script
# ---------------------------------------------------------------------------
warn "This will RESET the schema and re-insert all dummy data."
warn "Existing data will be lost."
echo ""

info "Running seed.py inside the '${API_SERVICE}' container …"
docker compose -f "${COMPOSE_FILE}" exec -T "${API_SERVICE}" python seed.py

echo ""
info "Seeding complete. Verify with:"
info "  curl -s http://localhost:8000/studies | python3 -m json.tool"
