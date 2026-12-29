#!/usr/bin/env bash
# docker_update.sh – forcefully pull the latest base images and rebuild the
# entire environment from scratch without using the Docker build cache.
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

# Base images referenced in the Compose stack / Dockerfiles
BASE_IMAGES=(
  "postgres:14"
  "node:20-alpine"
  "python:3.11-slim"
  "minio/minio"
)

# ---------------------------------------------------------------------------
# Pre-flight check
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
  error "docker is not installed or not in PATH."
  exit 1
fi

# ---------------------------------------------------------------------------
# Step 1 – Stop the current stack
# ---------------------------------------------------------------------------
info "=== Step 1/4: Stopping the current stack ==="
docker compose -f "${COMPOSE_FILE}" down
info "Stack stopped."

# ---------------------------------------------------------------------------
# Step 2 – Pull the latest versions of all base images
# ---------------------------------------------------------------------------
info "=== Step 2/4: Pulling latest base images ==="
for image in "${BASE_IMAGES[@]}"; do
  info "  Pulling ${image} …"
  docker pull "${image}" || warn "  Could not pull ${image} – skipping."
done
info "Base images updated."

# ---------------------------------------------------------------------------
# Step 3 – Rebuild all service images with no cache
# ---------------------------------------------------------------------------
info "=== Step 3/4: Rebuilding all service images (no-cache) ==="
docker compose -f "${COMPOSE_FILE}" build --no-cache --pull
info "All images rebuilt."

# ---------------------------------------------------------------------------
# Step 4 – Restart the stack
# ---------------------------------------------------------------------------
info "=== Step 4/4: Starting the updated stack ==="
docker compose -f "${COMPOSE_FILE}" up -d
info "Update complete. Running containers:"
docker compose -f "${COMPOSE_FILE}" ps
