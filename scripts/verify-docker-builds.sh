#!/usr/bin/env bash
# Verify all Umbra Docker images build successfully.
# Run from the repository root.
# Usage: ./scripts/verify-docker-builds.sh [--push] [--tag TAG]
# Exits 0 if all images build; non-zero on first failure.

set -euo pipefail

PUSH=false
TAG="local-verify"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --push) PUSH=true ;;
        --tag)  TAG="$2"; shift ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
    shift
done

DOCKERFILES=(
    "Dockerfile.server:umbra-server"
    "Dockerfile.client:umbra-client"
    "Dockerfile.api:umbra-api"
    "Dockerfile.web:umbra-web"
)

PASS=0
FAIL=0

for entry in "${DOCKERFILES[@]}"; do
    dockerfile="${entry%%:*}"
    image="${entry##*:}"
    full_tag="${image}:${TAG}"

    echo ""
    echo "==> Building ${full_tag} from ${dockerfile} ..."
    if docker build -f "${dockerfile}" -t "${full_tag}" . ; then
        echo "    BUILD OK: ${full_tag}"
        ((PASS++)) || true
        if [[ "${PUSH}" == "true" ]]; then
            docker push "${full_tag}"
            echo "    PUSH  OK: ${full_tag}"
        fi
    else
        echo "    BUILD FAIL: ${full_tag}" >&2
        ((FAIL++)) || true
    fi
done

echo ""
echo "=== Docker Build Verification ==="
echo "Results: ${PASS} succeeded, ${FAIL} failed"

if [[ "${FAIL}" -gt 0 ]]; then
    exit 1
fi
exit 0
