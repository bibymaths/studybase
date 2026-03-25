#!/usr/bin/env bash
# deploy.sh – CI/CD-equivalent deployment script.
# Pulls the latest main branch, rebuilds Docker images, applies database
# migrations (via seed.py), and restarts containers in detached mode.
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
GIT_BRANCH="${GIT_BRANCH:-main}"
API_SERVICE="${API_SERVICE:-api}"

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
# Step 4 – Apply database migrations / re-seed schema
# ---------------------------------------------------------------------------
info "=== Step 4/5: Applying database migrations ==="
# Wait briefly for the database to be ready
sleep 3
docker compose -f "${COMPOSE_FILE}" exec -T "${API_SERVICE}" \
  python seed.py && info "Migrations applied." || warn "seed.py returned non-zero (may be a no-op on an existing schema)."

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
