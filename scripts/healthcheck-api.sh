#!/usr/bin/env bash
# Umbra API health check
# Exits 0 if the API /health endpoint returns 200 with status "ok".
# Used by Docker HEALTHCHECK and monitoring systems.
#
# Usage:
#   ./scripts/healthcheck-api.sh [host] [port]
#
# Environment variables:
#   UMBRA_API_HOST   — API host (default: 127.0.0.1)
#   UMBRA_API_PORT   — API port (default: 8081)
#   UMBRA_API_KEY    — API bearer token (if auth is enabled)

set -euo pipefail

HOST="${UMBRA_API_HOST:-${1:-127.0.0.1}}"
PORT="${UMBRA_API_PORT:-${2:-8081}}"
URL="http://${HOST}:${PORT}/api/v1/health"
TIMEOUT=5

# Build curl auth header if API key is set
AUTH_ARGS=()
if [[ -n "${UMBRA_API_KEY:-}" ]]; then
    AUTH_ARGS=(-H "Authorization: Bearer ${UMBRA_API_KEY}")
fi

# Perform health check
HTTP_CODE=$(curl \
    --silent \
    --output /dev/null \
    --write-out "%{http_code}" \
    --max-time "${TIMEOUT}" \
    "${AUTH_ARGS[@]}" \
    "${URL}" 2>/dev/null) || {
    echo "UNHEALTHY: could not reach ${URL}" >&2
    exit 1
}

if [[ "${HTTP_CODE}" == "200" ]]; then
    echo "HEALTHY: ${URL} returned 200"
    exit 0
else
    echo "UNHEALTHY: ${URL} returned HTTP ${HTTP_CODE}" >&2
    exit 1
fi
