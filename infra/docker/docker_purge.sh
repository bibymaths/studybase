#!/usr/bin/env bash
# docker_purge.sh – DANGER: completely destroy the Docker Compose stack,
# including ALL data volumes (database, MinIO, API storage).
#
# This operation is IRREVERSIBLE. All persisted data will be permanently lost.
# The user must explicitly type "I UNDERSTAND" to proceed.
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

# ---------------------------------------------------------------------------
# Pre-flight check
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

# ---------------------------------------------------------------------------
# Destructive-action warning
# ---------------------------------------------------------------------------
echo ""
echo -e "${RED}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${RED}║                  ⚠  DESTRUCTIVE OPERATION ⚠                 ║${NC}"
echo -e "${RED}╠══════════════════════════════════════════════════════════════╣${NC}"
echo -e "${RED}║  This script will run:                                       ║${NC}"
echo -e "${RED}║    docker compose down -v --remove-orphans                   ║${NC}"
echo -e "${RED}║                                                               ║${NC}"
echo -e "${RED}║  This will PERMANENTLY DELETE:                               ║${NC}"
echo -e "${RED}║    • The PostgreSQL database volume  (db_data)               ║${NC}"
echo -e "${RED}║    • The MinIO object-storage volume (minio_data)            ║${NC}"
echo -e "${RED}║    • The API file-storage volume     (api_storage)           ║${NC}"
echo -e "${RED}║    • All orphaned containers and networks                    ║${NC}"
echo -e "${RED}║                                                               ║${NC}"
echo -e "${RED}║  ALL DATA WILL BE IRRECOVERABLY LOST.                        ║${NC}"
echo -e "${RED}║  Ensure you have a current backup before proceeding.         ║${NC}"
echo -e "${RED}╚══════════════════════════════════════════════════════════════╝${NC}"
echo ""

# ---------------------------------------------------------------------------
# Explicit confirmation gate
# ---------------------------------------------------------------------------
read -r -p "  Type exactly  I UNDERSTAND  to proceed, or anything else to abort: " CONFIRMATION

if [[ "${CONFIRMATION}" != "I UNDERSTAND" ]]; then
  warn "Confirmation not received. Aborting – no changes were made."
  exit 1
fi

# ---------------------------------------------------------------------------
# Execute purge
# ---------------------------------------------------------------------------
echo ""
warn "Confirmation accepted. Purging the stack and all volumes …"
docker compose -f "${COMPOSE_FILE}" down -v --remove-orphans

echo ""
info "Purge complete. All containers, networks, and volumes have been removed."
info "To rebuild the stack from scratch, run: ./docker_up.sh"
