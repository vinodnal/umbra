#!/usr/bin/env bash
# Healthcheck: Umbra Server daemon
# Checks that the server's embedded API is reachable and reports "running" state.
# Usage: ./scripts/healthcheck-server.sh [host] [port] [api_key]
# Exits 0 on healthy, 1 on failure.

set -euo pipefail

HOST="${1:-127.0.0.1}"
PORT="${2:-8081}"
API_KEY="${UMBRA_API_KEY:-${3:-changeme}}"
URL="http://${HOST}:${PORT}/api/v1/status"

response=$(curl -sf \
  --max-time 5 \
  --header "X-API-Key: ${API_KEY}" \
  "${URL}" 2>&1) || {
    echo "FAIL: Could not reach ${URL}" >&2
    exit 1
}

state=$(echo "${response}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('state',''))" 2>/dev/null || echo "")

case "${state}" in
    running|starting)
        echo "OK: Umbra server state=${state}"
        exit 0
        ;;
    *)
        echo "FAIL: Umbra server state='${state}' at ${URL}" >&2
        echo "      Full response: ${response}" >&2
        exit 1
        ;;
esac
