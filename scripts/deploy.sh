#!/usr/bin/env bash
# deploy.sh — One-click Umbra production deployment
#
# Usage:
#   ./scripts/deploy.sh            # deploy with default docker-compose.yml
#   ./scripts/deploy.sh --tls      # also start the Caddy TLS overlay
#   ./scripts/deploy.sh --down     # tear down the stack
#   ./scripts/deploy.sh --update   # pull latest images and redeploy
#
# Requirements: docker (with compose plugin v2), openssl

set -euo pipefail

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

info()    { echo -e "${CYAN}[umbra]${NC} $*"; }
success() { echo -e "${GREEN}[umbra]${NC} $*"; }
warn()    { echo -e "${YELLOW}[umbra]${NC} $*"; }
error()   { echo -e "${RED}[umbra]${NC} $*" >&2; exit 1; }

# ── Parse arguments ─────────────────────────────────────────────────────────
USE_TLS=false
ACTION=up

for arg in "$@"; do
  case "$arg" in
    --tls)    USE_TLS=true ;;
    --down)   ACTION=down ;;
    --update) ACTION=update ;;
    --help|-h)
      grep '^# ' "$0" | sed 's/^# //'
      exit 0
      ;;
    *) warn "Unknown argument: $arg (ignored)" ;;
  esac
done

# ── Locate repo root ─────────────────────────────────────────────────────────
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ── Prerequisite checks ───────────────────────────────────────────────────────
check_prereqs() {
  info "Checking prerequisites..."
  command -v docker >/dev/null 2>&1 || error "docker is not installed. See https://docs.docker.com/get-docker/"
  docker compose version >/dev/null 2>&1 || error "Docker Compose plugin v2 is required. Run: docker compose version"
  command -v openssl >/dev/null 2>&1 || warn "openssl not found — API key will use /dev/urandom fallback"
  success "Prerequisites OK"
}

# ── Generate random secrets if not set ───────────────────────────────────────
gen_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  else
    cat /dev/urandom | tr -dc 'a-f0-9' | head -c 64
  fi
}

# ── Ensure .env exists ────────────────────────────────────────────────────────
setup_env() {
  if [[ ! -f ".env" ]]; then
    info "Creating .env from .env.example..."
    cp .env.example .env

    API_KEY=$(gen_secret)
    GRAF_PASS=$(gen_secret | head -c 20)

    # Substitute placeholders
    sed -i.bak \
      -e "s|changeme-generate-with-openssl-rand-hex-32|${API_KEY}|g" \
      -e "s|^GRAFANA_PASSWORD=changeme|GRAFANA_PASSWORD=${GRAF_PASS}|g" \
      .env
    rm -f .env.bak

    warn "Generated random UMBRA_API_API_KEY and GRAFANA_PASSWORD."
    warn "They are saved in .env — keep that file secret and out of version control."
  else
    info ".env already exists — skipping generation."
  fi
}

# ── Ensure umbra.toml exists ──────────────────────────────────────────────────
setup_config() {
  if [[ ! -f "umbra.toml" ]]; then
    info "Creating umbra.toml from umbra.toml.example..."
    cp umbra.toml.example umbra.toml
    warn "Edit umbra.toml before running in production (set keys, transports, etc.)"
  else
    info "umbra.toml already exists — skipping."
  fi
}

# ── Build compose command ─────────────────────────────────────────────────────
compose_cmd() {
  local cmd="docker compose -f docker-compose.yml"
  [[ "$USE_TLS" == true ]] && cmd="$cmd -f docker-compose.tls.yml"
  echo "$cmd"
}

# ── Tear down ─────────────────────────────────────────────────────────────────
do_down() {
  info "Stopping Umbra stack..."
  $(compose_cmd) down --remove-orphans
  success "Stack stopped."
}

# ── Update ────────────────────────────────────────────────────────────────────
do_update() {
  info "Pulling latest images..."
  $(compose_cmd) pull
  info "Restarting services..."
  $(compose_cmd) up -d --remove-orphans
  print_summary
}

# ── Deploy ────────────────────────────────────────────────────────────────────
do_up() {
  check_prereqs
  setup_env
  setup_config

  info "Starting Umbra stack..."
  $(compose_cmd) up -d --remove-orphans

  # Wait for server to be healthy
  info "Waiting for server to become healthy (max 60s)..."
  for i in $(seq 1 12); do
    STATUS=$(docker compose ps --format json server 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('Health','unknown'))" 2>/dev/null || echo "unknown")
    if [[ "$STATUS" == "healthy" ]]; then
      success "Server is healthy."
      break
    fi
    sleep 5
    [[ $i -eq 12 ]] && warn "Server health check timed out — check: docker compose logs server"
  done

  print_summary
}

print_summary() {
  echo ""
  echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo -e "${GREEN}  Umbra is running!${NC}"
  echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo ""
  echo -e "  Tunnel server  →  ${CYAN}tcp://\$(hostname):9000${NC}"
  echo -e "  REST API       →  ${CYAN}http://\$(hostname):8081${NC}"
  echo -e "  Web dashboard  →  ${CYAN}http://\$(hostname):3001${NC}"
  echo -e "  Prometheus     →  ${CYAN}http://\$(hostname):9090${NC}"
  echo -e "  Grafana        →  ${CYAN}http://\$(hostname):3000${NC}"
  [[ "$USE_TLS" == true ]] && echo -e "  TLS (Caddy)    →  ${CYAN}https://\$(hostname)${NC}"
  echo ""
  echo -e "  Logs:          docker compose logs -f"
  echo -e "  Status:        docker compose ps"
  echo -e "  Stop:          ./scripts/deploy.sh --down"
  echo ""
}

# ── Dispatch ──────────────────────────────────────────────────────────────────
case "$ACTION" in
  up)     do_up ;;
  down)   do_down ;;
  update) do_update ;;
esac
