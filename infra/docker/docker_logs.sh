#!/usr/bin/env bash
# docker_logs.sh – tail (follow) logs from a service in the Compose stack.
#
# Usage:
#   ./docker_logs.sh           → follows the 'api' service logs (default)
#   ./docker_logs.sh api       → follows the 'api' service logs
#   ./docker_logs.sh db        → follows the 'db' (PostgreSQL) service logs
#   ./docker_logs.sh web       → follows the 'web' (Next.js) service logs
#   ./docker_logs.sh minio     → follows the 'minio' service logs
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
SERVICE="${1:-api}"

# ---------------------------------------------------------------------------
# Pre-flight check
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

info "Following logs for service '${SERVICE}' (Ctrl-C to stop) …"
docker compose -f "${COMPOSE_FILE}" logs -f "${SERVICE}"
