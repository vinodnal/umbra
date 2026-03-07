#!/usr/bin/env bash
# Healthcheck: Umbra Web dashboard (Next.js)
# Checks that the Next.js dev/production server responds with HTTP 200.
# Usage: ./scripts/healthcheck-web.sh [host] [port]
# Exits 0 on healthy, 1 on failure.

set -euo pipefail

HOST="${1:-127.0.0.1}"
PORT="${2:-3001}"
URL="http://${HOST}:${PORT}/"

http_code=$(curl -so /dev/null --max-time 5 -w "%{http_code}" "${URL}" 2>&1) || {
    echo "FAIL: Could not reach ${URL}" >&2
    exit 1
}

if [[ "${http_code}" -ge 200 && "${http_code}" -lt 400 ]]; then
    echo "OK: Umbra web dashboard responding HTTP ${http_code} at ${URL}"
    exit 0
else
    echo "FAIL: Umbra web dashboard returned HTTP ${http_code} at ${URL}" >&2
    exit 1
fi
