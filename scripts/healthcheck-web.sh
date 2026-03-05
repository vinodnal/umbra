#!/usr/bin/env bash
# Umbra web dashboard health check
# Checks that the Next.js frontend returns a 200 response on /.
#
# Usage:
#   ./scripts/healthcheck-web.sh [host] [port]
#
# Environment variables:
#   UMBRA_WEB_HOST — Web server host (default: 127.0.0.1)
#   UMBRA_WEB_PORT — Web server port (default: 3000)

set -euo pipefail

HOST="${UMBRA_WEB_HOST:-${1:-127.0.0.1}}"
PORT="${UMBRA_WEB_PORT:-${2:-3000}}"
URL="http://${HOST}:${PORT}/"
TIMEOUT=5

HTTP_CODE=$(curl \
    --silent \
    --output /dev/null \
    --write-out "%{http_code}" \
    --max-time "${TIMEOUT}" \
    "${URL}" 2>/dev/null) || {
    echo "UNHEALTHY: could not reach ${URL}" >&2
    exit 1
}

if [[ "${HTTP_CODE}" =~ ^[23] ]]; then
    echo "HEALTHY: ${URL} returned ${HTTP_CODE}"
    exit 0
else
    echo "UNHEALTHY: ${URL} returned HTTP ${HTTP_CODE}" >&2
    exit 1
fi
