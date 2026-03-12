"""PM2 backend for managing the Umbra dev stack.

PM2 (https://pm2.keymetrics.io/) is a Node.js process manager that provides:
  - Crash-restart with configurable back-off and max-restart limits
  - Per-process merged log files
  - JSON process list (pm2 jlist) for programmatic status queries
  - Cross-platform support (Windows, macOS, Linux)

Install PM2 once globally:
    pnpm add -g pm2
    # or: npm install -g pm2

Then use:
    umbra dev up       # starts/reuses PM2 apps
    umbra dev down     # stops and removes PM2 apps
    umbra dev ps       # shows PM2-sourced status table
    umbra dev restart  # gracefully restarts one or all apps
    umbra dev logs     # tails log files (PM2-managed paths)
"""

from __future__ import annotations

import json
from pathlib import Path  # noqa: TC003
import platform
import shutil
import subprocess
from typing import Any

from ._const import COMPONENTS, DEV_LOG_DIR, PM2_APP_PREFIX, PM2_CONFIG_FILE
from ._errors import DevError

# ── Binary discovery ──────────────────────────────────────────────────────────


def find_pm2() -> str | None:
    """Return the absolute path to the pm2 binary, or None if not installed."""
    # On Windows, global npm/pnpm installs create pm2.cmd wrappers.
    candidates = ["pm2", "pm2.cmd"] if platform.system() == "Windows" else ["pm2"]
    for name in candidates:
        path = shutil.which(name)
        if path:
            return path
    return None


def require_pm2() -> str:
    """Return the pm2 binary path, or raise :class:`DevError` with install instructions."""
    path = find_pm2()
    if path:
        return path
    raise DevError(
        "pm2 is not installed.",
        hint=(
            "Install it globally with one of:\n"
            "  pnpm add -g pm2\n"
            "  npm  install -g pm2\n\n"
            "Then re-run: umbra dev up"
        ),
    )


# ── pm2.config.cjs generation ─────────────────────────────────────────────────

# The config uses __dirname (the workspace root — where pm2.config.cjs lives)
# so no absolute paths are hard-coded: the file is safe to commit.
# The OS shell (cmd /c on Windows, /bin/sh -c on Unix) is used to spawn each
# process so that PATH, .cmd wrappers, and shell shims all resolve correctly.
_PM2_CONFIG_TEMPLATE = """\
/* pm2.config.cjs - Umbra dev stack process definitions.
 * Generated / refreshed by `umbra dev up` — do NOT edit manually.
 * Re-generate:  umbra dev up          (with --reload for server/client)
 *               umbra dev up --no-watch  (without --reload) */
'use strict';
const path   = require('path');
const isWin  = process.platform === 'win32';
const root   = __dirname;  // workspace root (same directory as this file)

/**
 * Build a PM2 app entry that spawns *cmd* via the OS shell so that
 * PATH, .cmd wrappers (pnpm.cmd, node.cmd …) and shell shims work on
 * every platform.
 */
function shellApp(name, cmd, logName, opts) {{
  const logFile = path.join(root, '.umbra-dev-logs', logName + '.log');
  return {{
    name,
    // Spawn via OS shell — the only reliable cross-platform approach for
    // executables that may be .cmd wrappers (pnpm, uv) on Windows.
    script     : isWin ? 'cmd' : '/bin/sh',
    interpreter: 'none',
    args       : isWin ? `/c "${{cmd}}"` : `-c "${{cmd}}"`,
    cwd        : root,
    // Merge stdout + stderr into a single log file so `umbra dev logs`
    // works with a single path per component.
    out_file        : logFile,
    error_file      : logFile,
    merge_logs      : true,
    log_date_format : 'YYYY-MM-DD HH:mm:ss',
    ...opts,
  }};
}}

module.exports = {{
  apps: [
    shellApp(
      'umbra-server',
      'uv run --no-sync umbra start --config config/dev-server.toml{reload_server}',
      'server',
      {{ autorestart: true,  max_restarts: 10, restart_delay: 2000 }}
    ),
    shellApp(
      'umbra-client',
      'uv run --no-sync umbra start --config config/dev-client.toml{reload_client}',
      'client',
      {{ autorestart: true,  max_restarts: 10, restart_delay: 2000 }}
    ),
    shellApp(
      'umbra-web',
      'pnpm --filter umbra-web dev',
      'web',
      {{ autorestart: false, max_restarts: 3,  restart_delay: 3000 }}
    ),
  ],
}};
"""


def write_pm2_config(root: Path, *, watch: bool = True) -> Path:
    """Write (or overwrite) ``pm2.config.cjs`` in the workspace root.

    *watch* controls whether ``--reload`` is appended to server/client
    commands (enables hupper file-watcher auto-reload).

    Returns the path to the written file.
    """
    log_dir = root / DEV_LOG_DIR
    log_dir.mkdir(exist_ok=True)

    reload_flag = " --reload" if watch else ""
    content = _PM2_CONFIG_TEMPLATE.format(
        reload_server=reload_flag,
        reload_client=reload_flag,
    )
    config_path = root / PM2_CONFIG_FILE
    config_path.write_text(content, encoding="utf-8")
    return config_path


# ── Core PM2 operations ───────────────────────────────────────────────────────


def pm2_start(root: Path, names: list[str] | None = None) -> None:
    """Start (or resume) PM2 apps defined in ``pm2.config.cjs``.

    *names*: short component names to start (e.g. ``['server', 'web']``).
    Pass ``None`` to start all apps in the config.

    If an app is already ``online`` in PM2, this call is a no-op for it.
    Raises :class:`DevError` if pm2 is missing or exits non-zero.
    """
    pm2 = require_pm2()
    config = root / PM2_CONFIG_FILE
    if not config.exists():
        raise DevError(
            f"{PM2_CONFIG_FILE} not found in {root}.",
            hint="Run 'umbra dev up' — it writes the config file before starting.",
        )

    if names:
        only = ",".join(f"{PM2_APP_PREFIX}{n}" for n in names)
        cmd = [pm2, "start", str(config), "--update-env", "--only", only]
    else:
        cmd = [pm2, "start", str(config), "--update-env"]

    _pm2_run(cmd, root)


def pm2_stop(root: Path, names: list[str] | None = None) -> None:
    """Stop and remove PM2 apps from the PM2 process list.

    *names*: short component names to stop. Pass ``None`` to stop all
    known umbra components.  Missing apps are silently ignored.
    """
    pm2 = require_pm2()
    app_names = (
        [f"{PM2_APP_PREFIX}{n}" for n in names]
        if names
        else [f"{PM2_APP_PREFIX}{n}" for n in COMPONENTS]
    )
    for app_name in app_names:
        # ``pm2 delete`` stops + removes from PM2's list in one step.
        # We suppress errors because the app may not exist (already stopped).
        _pm2_run([pm2, "delete", app_name], root, check=False)


def pm2_restart(root: Path, names: list[str] | None = None) -> None:
    """Restart PM2 apps (stops existing process and starts fresh).

    *names*: short component names. Pass ``None`` to restart all known apps.
    Missing apps are silently ignored.
    """
    pm2 = require_pm2()
    app_names = (
        [f"{PM2_APP_PREFIX}{n}" for n in names]
        if names
        else [f"{PM2_APP_PREFIX}{n}" for n in COMPONENTS]
    )
    for app_name in app_names:
        _pm2_run([pm2, "restart", app_name], root, check=False)


# ── Process-status queries ────────────────────────────────────────────────────


def pm2_list(root: Path) -> list[dict[str, Any]]:
    """Return PM2 ``jlist`` data filtered to umbra-* processes.

    Runs ``pm2 jlist`` (JSON list), parses the output, and returns only
    entries whose ``name`` starts with ``PM2_APP_PREFIX``.

    Returns an empty list if PM2 is not installed, not running, or the
    output cannot be parsed.
    """
    pm2 = find_pm2()
    if not pm2:
        return []
    try:
        result = subprocess.run(  # noqa: S603
            [pm2, "--no-color", "jlist"],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        if result.returncode != 0:
            return []
        # PM2 sometimes emits log lines before the JSON when the daemon is
        # first starting. Find the first '[' to start JSON parsing.
        out = result.stdout
        json_start = out.find("[")
        if json_start == -1:
            return []
        data: list[dict[str, Any]] = json.loads(out[json_start:])
        return [
            p for p in data if isinstance(p, dict) and p.get("name", "").startswith(PM2_APP_PREFIX)
        ]
    except (json.JSONDecodeError, subprocess.TimeoutExpired, OSError, ValueError):
        return []


def pm2_process_info(root: Path, name: str) -> dict[str, Any] | None:
    """Return the PM2 process-info dict for a single *name*, or ``None``."""
    target = f"{PM2_APP_PREFIX}{name}"
    for proc in pm2_list(root):
        if proc.get("name") == target:
            return proc
    return None


def pm2_status_str(proc: dict[str, Any]) -> str:
    """Return a Rich-formatted status string for a PM2 process dict."""
    env = proc.get("pm2_env", {})
    status = env.get("status", "unknown")
    restarts = int(env.get("restart_time", 0))
    status_map = {
        "online": "[green]online[/green]",
        "stopping": "[yellow]stopping…[/yellow]",
        "stopped": "[dim]stopped[/dim]",
        "launching": "[yellow]launching…[/yellow]",
        "errored": "[red]errored[/red]",
        "one-launch-status": "[yellow]??? (one-launch)[/yellow]",
        "deleted": "[dim]deleted[/dim]",
    }
    label = status_map.get(status, f"[dim]{status}[/dim]")
    if restarts > 0:
        label += f"  [dim](↺ {restarts})[/dim]"
    return label


def pm2_pid(proc: dict[str, Any]) -> int:
    """Return the OS PID from a PM2 process dict, or -1 if unavailable."""
    pid = proc.get("pid")
    try:
        return int(pid) if pid is not None else -1
    except (TypeError, ValueError):
        return -1


# ── Internal helper ───────────────────────────────────────────────────────────


def _pm2_run(
    cmd: list[str],
    cwd: Path,
    *,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Execute a pm2 sub-command.

    *check*: if True, raise :class:`DevError` when the exit code is non-zero.
    """
    try:
        result = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        raise DevError(f"pm2 command timed out: {' '.join(cmd[:3])}") from exc
    except FileNotFoundError as exc:
        raise DevError(
            f"pm2 binary not found: {cmd[0]}",
            hint="Install pm2:  pnpm add -g pm2",
        ) from exc
    except OSError as exc:
        raise DevError(f"Failed to run pm2: {exc}") from exc

    if check and result.returncode != 0:
        stderr = result.stderr.strip()
        stdout = result.stdout.strip()
        detail = stderr or stdout or "(no output)"
        # Truncate very long pm2 error blobs.
        if len(detail) > 300:
            detail = detail[:300] + "…"
        raise DevError(
            f"pm2 exited {result.returncode}: {detail}",
            hint="Check full logs with:  pm2 logs --err",
        )
    return result
