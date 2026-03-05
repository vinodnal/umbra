#!/usr/bin/env bash
# scripts/verify-docker-builds.sh
#
# Verify that all Umbra Dockerfiles build successfully.
# Each image is built with --no-cache and a unique test tag, then removed.
#
# Usage:
#   ./scripts/verify-docker-builds.sh [--no-cache] [--keep]
#
# Flags:
#   --no-cache   Pass --no-cache to every docker build (default: off)
#   --keep       Keep the test images instead of removing them after
#
# Exit code: 0 if all images build successfully, 1 otherwise.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

NO_CACHE=""
KEEP=false

for arg in "$@"; do
  case "$arg" in
    --no-cache) NO_CACHE="--no-cache" ;;
    --keep)     KEEP=true ;;
    *) echo "Unknown flag: $arg"; exit 1 ;;
  esac
done

# ── Image definitions ──────────────────────────────────────────────────────────
# Format: "dockerfile:image-tag"
IMAGES=(
  "Dockerfile.api:umbra-verify-api"
  "Dockerfile.server:umbra-verify-server"
  "Dockerfile.client:umbra-verify-client"
  "Dockerfile.web:umbra-verify-web"
)

PASSED=0
FAILED=0
FAILED_IMAGES=()

# ── Build loop ─────────────────────────────────────────────────────────────────
cd "$REPO_ROOT"

for entry in "${IMAGES[@]}"; do
  dockerfile="${entry%%:*}"
  tag="${entry##*:}"

  echo ""
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo "  Building  $dockerfile  →  $tag"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

  if docker build $NO_CACHE -f "$dockerfile" -t "$tag" .; then
    echo "  ✅  $dockerfile  PASSED"
    PASSED=$((PASSED + 1))

    if [ "$KEEP" = false ]; then
      docker rmi "$tag" >/dev/null 2>&1 || true
    fi
  else
    echo "  ❌  $dockerfile  FAILED"
    FAILED=$((FAILED + 1))
    FAILED_IMAGES+=("$dockerfile")
  fi
done

# ── Summary ────────────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Results: $PASSED passed, $FAILED failed"

if [ "${#FAILED_IMAGES[@]}" -gt 0 ]; then
  echo "  Failed images:"
  for img in "${FAILED_IMAGES[@]}"; do
    echo "    • $img"
  done
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  exit 1
fi

echo "  All Docker images built successfully."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
exit 0
