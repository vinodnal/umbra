#!/usr/bin/env bash
# Healthcheck: All Umbra services
# Runs all individual healthchecks and prints a summary.
# Usage: ./scripts/healthcheck-all.sh [api_host] [api_port] [web_port] [api_key]
# Exits 0 only if every service is healthy.

set -uo pipefail

API_HOST="${1:-127.0.0.1}"
API_PORT="${2:-8081}"
WEB_PORT="${3:-3001}"
export UMBRA_API_KEY="${UMBRA_API_KEY:-${4:-changeme}}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PASS=0
FAIL=0

run_check() {
    local label="$1"; shift
    if "$@" 2>/dev/null; then
        echo "  [PASS] ${label}"
        ((PASS++)) || true
    else
        echo "  [FAIL] ${label}" >&2
        ((FAIL++)) || true
    fi
}

echo "=== Umbra Health Check ==="
run_check "API   (${API_HOST}:${API_PORT})" \
    "${SCRIPT_DIR}/healthcheck-api.sh" "${API_HOST}" "${API_PORT}"
run_check "Server (${API_HOST}:${API_PORT})" \
    "${SCRIPT_DIR}/healthcheck-server.sh" "${API_HOST}" "${API_PORT}"
run_check "Web   (${API_HOST}:${WEB_PORT})" \
    "${SCRIPT_DIR}/healthcheck-web.sh" "${API_HOST}" "${WEB_PORT}"

echo ""
echo "Results: ${PASS} passed, ${FAIL} failed"

if [[ "${FAIL}" -gt 0 ]]; then
    exit 1
fi
exit 0
