#!/usr/bin/env bash
# optimize_db.sh — PostgreSQL VACUUM helper for Studybase
#
# Usage:
#   ./optimize_db.sh            # Run VACUUM ANALYZE (no exclusive locks; safe under normal load)
#   ./optimize_db.sh --deep     # Run VACUUM FULL (acquires exclusive locks, rewrites tables)
#
# Environment overrides:
#   COMPOSE_FILE   Path to docker-compose.yml  (default: infra/docker-compose.yml)
#   DB_SERVICE     Compose service name         (default: db)
#   DB_NAME        Database name                (default: studybase_db)
#   DB_USER        Database user                (default: postgres)

set -euo pipefail

# Paths below are relative to the repository root.
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

# ---------------------------------------------------------------------------
# Color-coded logging helpers
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
RESET='\033[0m'

info()  { echo -e "${GREEN}[INFO]${RESET}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${RESET}  $*"; }
error() { echo -e "${RED}[ERROR]${RESET} $*" >&2; }

# ---------------------------------------------------------------------------
# Configuration (override via environment variables)
# ---------------------------------------------------------------------------
COMPOSE_FILE="${COMPOSE_FILE:-infra/docker-compose.yml}"
DB_SERVICE="${DB_SERVICE:-db}"
DB_NAME="${DB_NAME:-studybase_db}"
DB_USER="${DB_USER:-postgres}"
DEEP=false

# ---------------------------------------------------------------------------
# Parse arguments
# ---------------------------------------------------------------------------
for arg in "$@"; do
    case "$arg" in
        --deep)
            DEEP=true
            ;;
        --help|-h)
            echo "Usage: $0 [--deep]"
            echo ""
            echo "  (no flag)  Run VACUUM ANALYZE — updates planner statistics with minimal locking (no exclusive locks; safe under normal load)."
            echo "  --deep     Run VACUUM FULL   — rewrites tables and reclaims disk space."
            echo "             WARNING: VACUUM FULL acquires an exclusive lock on each"
            echo "             table; the database will be unresponsive during the run."
            exit 0
            ;;
        *)
            error "Unknown argument: $arg"
            exit 1
            ;;
    esac
done

# ---------------------------------------------------------------------------
# Preflight check: docker and docker compose must be available
# ---------------------------------------------------------------------------
if ! command -v docker &>/dev/null; then
    error "'docker' command not found. Install Docker first."
    exit 1
fi
if ! docker compose version &>/dev/null; then
    error "'docker compose' plugin not found. Install the Docker Compose plugin."
    exit 1
fi

# ---------------------------------------------------------------------------
# Preflight check: docker compose file must exist
# ---------------------------------------------------------------------------
if [[ ! -f "$COMPOSE_FILE" ]]; then
    error "docker-compose file not found: $COMPOSE_FILE"
    error "Run this script from the repository root, or set COMPOSE_FILE."
    exit 1
fi

# ---------------------------------------------------------------------------
# Check that the DB container is running
# ---------------------------------------------------------------------------
info "Checking that the '${DB_SERVICE}' container is running …"
if ! docker compose -f "$COMPOSE_FILE" ps --services --filter "status=running" \
        | grep -q "^${DB_SERVICE}$"; then
    error "Container '${DB_SERVICE}' is not running. Start the stack first:"
    error "  ./docker_up.sh"
    exit 1
fi

# ---------------------------------------------------------------------------
# Execute the appropriate VACUUM command
# ---------------------------------------------------------------------------
if [[ "$DEEP" == "true" ]]; then
    warn "Running VACUUM FULL on database '${DB_NAME}'."
    warn "This will acquire an exclusive lock on every table."
    warn "The database will be UNRESPONSIVE for the duration of this operation."
    echo ""
    read -r -p "$(echo -e "${YELLOW}[WARN]${RESET}  Type 'I UNDERSTAND' to proceed: ")" CONFIRM
    if [[ "$CONFIRM" != "I UNDERSTAND" ]]; then
        info "Aborted by operator. No changes were made."
        exit 0
    fi

    info "Running VACUUM FULL on '${DB_NAME}' …"
    docker compose -f "$COMPOSE_FILE" exec -T "$DB_SERVICE" \
        psql -U "$DB_USER" -d "$DB_NAME" -c "VACUUM FULL;"
    info "VACUUM FULL complete. Tables have been rewritten and disk space reclaimed."
else
    info "Running VACUUM ANALYZE on '${DB_NAME}' …"
    docker compose -f "$COMPOSE_FILE" exec -T "$DB_SERVICE" \
        psql -U "$DB_USER" -d "$DB_NAME" -c "VACUUM ANALYZE;"
    info "VACUUM ANALYZE complete. Planner statistics updated."
fi
