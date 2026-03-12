"""Component definitions and shared constants for the dev subpackage."""

from __future__ import annotations

from typing import Any

# ── PM2 naming ────────────────────────────────────────────────────────────────

# All PM2 app names managed by umbra-dev use this prefix.
PM2_APP_PREFIX = "umbra-"

# Short component name → PM2 process name
PM2_APP_NAMES: dict[str, str] = {
    "server": "umbra-server",
    "client": "umbra-client",
    "web": "umbra-web",
}

# ── Component definitions ─────────────────────────────────────────────────────

# Each entry:
#   cmd              - launch command list
#   desc             - short human description
#   port             - primary port to poll on startup (TCP connect check)
#   api_port         - embedded REST API port (None if not applicable)
#   supports_reload  - whether --reload (hupper) is meaningful for this component
#   pm2_autorestart  - whether PM2 should automatically restart on crash
#   pm2_max_restarts - max PM2 restart attempts before it marks process as errored
COMPONENTS: dict[str, dict[str, Any]] = {
    "server": {
        "cmd": ["uv", "run", "--no-sync", "umbra", "start", "--config", "config/dev-server.toml"],
        "desc": "Tunnel server  (API :8081)",
        "port": 9000,
        "ready_port": 9000,  # Noise IK listener - starts immediately
        "api_port": 8081,
        "supports_reload": True,
        "pm2_autorestart": True,
        "pm2_max_restarts": 10,
    },
    "client": {
        "cmd": ["uv", "run", "--no-sync", "umbra", "start", "--config", "config/dev-client.toml"],
        "desc": "Tunnel client  (SOCKS5 :1080 / HTTP :8080 / API :8082 / metrics :9101)",
        "port": 1080,
        "ready_port": 8082,  # API starts immediately; SOCKS5 only after tunnel connects
        "api_port": 8082,
        "supports_reload": True,
        "pm2_autorestart": True,
        "pm2_max_restarts": 10,
    },
    "web": {
        "cmd": ["pnpm", "--filter", "umbra-web", "dev"],
        "desc": "Next.js dashboard  :3000",
        "port": 3000,
        "ready_port": 3000,
        "api_port": None,
        "supports_reload": False,
        "pm2_autorestart": False,
        "pm2_max_restarts": 3,
    },
}

# Note: there is NO standalone "api" component. Each daemon embeds its own API
# server. The server API runs on :8081 and the client API runs on :8082.
# Use the endpoint switcher in the web dashboard to toggle between them.

# ── File / directory names ────────────────────────────────────────────────────

DEV_LOG_DIR = ".umbra-dev-logs"
PM2_CONFIG_FILE = "pm2.config.cjs"

# Maps dev component names → TOML config files (relative to workspace root).
# Used by dev_logs to resolve structured log file paths.
DEV_COMPONENT_CONFIGS: dict[str, str] = {
    "server": "config/dev-server.toml",
    "client": "config/dev-client.toml",
}

# ── Display ───────────────────────────────────────────────────────────────────

# Per-component Rich colour names for prefixed log output.
LOG_COLORS: dict[str, str] = {
    "server": "cyan",
    "client": "green",
    "web": "magenta",
}

# Rich colour map for structlog ConsoleRenderer log levels.
LEVEL_COLORS: dict[str, str] = {
    "trace": "dim",
    "debug": "dim",
    "info": "cyan",
    "warning": "yellow",
    "warn": "yellow",
    "error": "red",
    "critical": "bold red",
}

# State directories that must exist before daemons start.
STATE_DIRS: list[str] = [
    "state/twitter-server",
    "state/twitter-client",
    "state/whatsapp-server",
    "state/whatsapp-client",
    "state/messenger-server",
    "state/messenger-client",
    "state/instagram-server",
    "state/instagram-client",
]
