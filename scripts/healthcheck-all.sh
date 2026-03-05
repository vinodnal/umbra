#!/usr/bin/env bash
# Run all Umbra health checks and report overall status.
#
# Usage:
#   ./scripts/healthcheck-all.sh
#
# Returns exit code 0 only if ALL checks pass.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FAILED=0

run_check() {
    local name="$1"
    local script="$2"
    shift 2

    printf "Checking %-20s ... " "${name}"
    if "${SCRIPT_DIR}/${script}" "$@" &>/dev/null; then
        echo "OK"
    else
        echo "FAILED"
        FAILED=$((FAILED + 1))
    fi
}

echo "=== Umbra Health Checks ==="
echo ""

run_check "API"        "healthcheck-api.sh"
run_check "Server"     "healthcheck-server.sh"
run_check "Web"        "healthcheck-web.sh"

echo ""
if [[ "${FAILED}" -eq 0 ]]; then
    echo "All checks passed."
    exit 0
else
    echo "${FAILED} check(s) FAILED." >&2
    exit 1
fi
