#!/usr/bin/env bash
# Healthcheck: Umbra REST API
# Usage: ./scripts/healthcheck-api.sh [host] [port] [api_key]
# Exits 0 on healthy, 1 on failure.

set -euo pipefail

HOST="${1:-127.0.0.1}"
PORT="${2:-8081}"
API_KEY="${UMBRA_API_KEY:-${3:-changeme}}"
URL="http://${HOST}:${PORT}/api/v1/health"

response=$(curl -sf \
  --max-time 5 \
  --header "X-API-Key: ${API_KEY}" \
  "${URL}" 2>&1) || {
    echo "FAIL: Could not reach ${URL}" >&2
    exit 1
}

status=$(echo "${response}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('status',''))" 2>/dev/null || echo "")

if [[ "${status}" == "ok" ]]; then
    echo "OK: Umbra API is healthy at ${URL}"
    exit 0
else
    echo "FAIL: Unexpected response from ${URL}: ${response}" >&2
    exit 1
fi
