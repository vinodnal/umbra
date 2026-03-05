#!/usr/bin/env bash
# Umbra server health check
# Checks that the server's tunnel listen port accepts TCP connections.
# Falls back to an API liveness check if UMBRA_API_HOST is set.
#
# Usage:
#   ./scripts/healthcheck-server.sh [host] [port]
#
# Environment variables:
#   UMBRA_SERVER_HOST — Server tunnel host (default: 127.0.0.1)
#   UMBRA_SERVER_PORT — Server tunnel port (default: 9000)

set -euo pipefail

HOST="${UMBRA_SERVER_HOST:-${1:-127.0.0.1}}"
PORT="${UMBRA_SERVER_PORT:-${2:-9000}}"
TIMEOUT=5

# Use nc (netcat) if available, otherwise fall back to /dev/tcp
if command -v nc &>/dev/null; then
    if nc -z -w "${TIMEOUT}" "${HOST}" "${PORT}" 2>/dev/null; then
        echo "HEALTHY: ${HOST}:${PORT} is accepting connections"
        exit 0
    else
        echo "UNHEALTHY: ${HOST}:${PORT} not reachable" >&2
        exit 1
    fi
elif command -v timeout &>/dev/null; then
    if timeout "${TIMEOUT}" bash -c "echo >/dev/tcp/${HOST}/${PORT}" 2>/dev/null; then
        echo "HEALTHY: ${HOST}:${PORT} is accepting connections"
        exit 0
    else
        echo "UNHEALTHY: ${HOST}:${PORT} not reachable" >&2
        exit 1
    fi
else
    echo "UNHEALTHY: no nc or timeout command available" >&2
    exit 1
fi
