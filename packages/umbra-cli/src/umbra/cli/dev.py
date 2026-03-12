"""Umbra dev subcommands — manage the full development stack from one CLI."""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import platform
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Annotated, Any, cast

from rich.console import Console
from rich.markup import escape as _markup_escape
from rich.table import Table
import typer

console = Console()
err_console = Console(stderr=True, style="bold red")

dev_app = typer.Typer(
    name="dev",
    help="Development environment management (setup, run, test, lint, build).",
    no_args_is_help=True,
)

# ── Constants ─────────────────────────────────────────────────────────────────

# Each entry: cmd = launch command, desc = short description, port = primary port,
# api_port = port of the embedded REST API (None if not applicable).
_COMPONENTS = {
    "server": {
        "cmd": ["uv", "run", "--no-sync", "umbra", "start", "--config", "config/dev-server.toml"],
        "desc": "Tunnel server  (API :8081)",
        "port": 9000,
        "api_port": 8081,
        "supports_reload": True,
    },
    "client": {
        "cmd": ["uv", "run", "--no-sync", "umbra", "start", "--config", "config/dev-client.toml"],
        "desc": "Tunnel client  (SOCKS5 :1080 / HTTP :8080 / API :8082 / metrics :9101)",
        "port": 1080,
        "api_port": 8082,
        "supports_reload": True,
    },
    "web": {
        "cmd": ["pnpm", "--filter", "umbra-web", "dev"],
        "desc": "Next.js dashboard  :3000",
        "port": 3000,
        "api_port": None,
        "supports_reload": False,
    },
}

# Note: there is NO standalone "api" component. Each daemon embeds its own API
# server.  The server API runs on :8081 and the client API runs on :8082.
# Use the endpoint switcher in the web dashboard to toggle between them.

_DEV_STATE_FILE = ".umbra-dev.json"
_DEV_LOG_DIR = ".umbra-dev-logs"


# ── Helpers ───────────────────────────────────────────────────────────────────


def _find_root() -> Path:
    """Walk up from CWD to find the workspace root (has pyproject.toml with uv.workspace)."""
    candidate = Path.cwd()
    for _ in range(10):
        toml = candidate / "pyproject.toml"
        if toml.exists() and "[tool.uv.workspace]" in toml.read_text(encoding="utf-8"):
            return candidate
        parent = candidate.parent
        if parent == candidate:
            break
        candidate = parent
    # Fallback: directory where this file lives (packages/umbra-cli/src/umbra/cli)
    return Path(__file__).parents[5]


def _load_state(root: Path) -> dict[str, Any]:
    state_file = root / _DEV_STATE_FILE
    if state_file.exists():
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
        except json.JSONDecodeError:
            return {}
    return {}


def _save_state(root: Path, state: dict[str, Any]) -> None:
    (root / _DEV_STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")


def _start_component(root: Path, state: dict[str, Any], name: str, *, reload: bool = False) -> bool:
    """Start one component, update state, and print status. Returns success."""
    if name not in _COMPONENTS:
        err_console.print(f"Unknown component: {name!r}. Choose from: {', '.join(_COMPONENTS)}")
        return False

    existing = state.get(name, {})
    if existing and _pid_alive(existing.get("pid", -1)):
        console.print(f"[yellow]{name:8s}[/yellow]  already running (PID {existing['pid']})")
        return True

    cfg = _COMPONENTS[name]

    # Check for port conflicts with foreign processes before spawning.
    ports_to_check: list[int] = [
        cast("int", p) for p in (cfg.get("port"), cfg.get("api_port")) if p is not None
    ]
    for port in ports_to_check:
        if _port_in_use(port):
            owner = _port_owner(port)
            owner_hint = f" ({owner})" if owner else ""
            err_console.print(
                f"{name}: port :{port} is already in use{owner_hint}.\n"
                f"  Stop whatever is holding it and retry, or check with: "
                f"[cyan]umbra dev doctor[/cyan]"
            )
            return False

    log_dir = root / _DEV_LOG_DIR
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"{name}.log"

    with open(log_file, "w", encoding="utf-8") as lf:
        lf.write(f"{'=' * 60}\nStarted at {time.strftime('%Y-%m-%d %H:%M:%S')}\n{'=' * 60}\n")
        is_windows = platform.system() == "Windows"
        cmd_list = list(cfg["cmd"])  # type: ignore[call-overload]
        if reload and cfg.get("supports_reload"):
            cmd_list.append("--reload")
        cmd_arg: list[str] | str = subprocess.list2cmdline(cmd_list) if is_windows else cmd_list
        proc = subprocess.Popen(  # noqa: S603
            cmd_arg,
            cwd=root,
            stdout=lf,
            stderr=lf,
            shell=is_windows,
            creationflags=(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if is_windows else 0),
        )

    state[name] = {"pid": proc.pid, "log": str(log_file.relative_to(root)), "reload": reload}
    _save_state(root, state)

    # Wait for the primary port to become reachable (confirms successful bind).
    primary_port: int | None = cfg.get("port")  # type: ignore[assignment]
    if primary_port:
        console.print(
            f"[dim]{name:8s}  starting (PID {proc.pid})...[/dim]",
            end=" ",
        )
        came_up = _wait_for_port(primary_port, timeout=15.0)
        if not _pid_alive(proc.pid):
            console.print("[red]FAILED[/red]")
            err_console.print(
                f"{name}: process exited immediately. "
                f"Check [cyan].umbra-dev-logs/{name}.log[/cyan] for details."
            )
            del state[name]
            _save_state(root, state)
            return False
        status = (
            "[green]ready[/green]" if came_up else "[yellow]started (port not yet open)[/yellow]"
        )
        console.print(status)
    console.print(
        f"[green]{name:8s}[/green]  started (PID {proc.pid}) "
        f"-> [dim]{cfg['desc']}[/dim]  log: [cyan].umbra-dev-logs/{name}.log[/cyan]"
    )
    return True


def _stop_component(root: Path, state: dict[str, Any], name: str) -> None:
    info = state.get(name)
    if not info:
        console.print(f"[dim]{name:8s}  not tracked[/dim]")
        return
    pid = info.get("pid", -1)
    if _pid_alive(pid):
        _kill_pid(pid)
        if _pid_alive(pid):
            err_console.print(f"{name:8s}  WARNING: process still alive after kill (PID {pid})")
        else:
            console.print(f"[red]{name:8s}[/red]  stopped (PID {pid})")
    else:
        console.print(f"[dim]{name:8s}  was not running (PID {pid})[/dim]")
    del state[name]
    _save_state(root, state)

    # Confirm the primary port is released so the next 'dev up' won't see a
    # false positive from a zombie socket still in TIME_WAIT.
    primary_port: int | None = _COMPONENTS.get(name, {}).get("port")  # type: ignore[assignment]
    if primary_port and _port_in_use(primary_port):
        # Give the OS up to 2 s to reclaim the port.
        freed = not _wait_for_port(primary_port, timeout=2.0, interval=0.2)
        if not freed:
            console.print(
                f"[dim]{name:8s}  note: port :{primary_port} still in use (TIME_WAIT — "
                f"safe to ignore)[/dim]"
            )


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.wintypes.DWORD(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return int(exit_code.value) == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        # PermissionError: process exists but we lack permission to signal it
        # (treat as alive so callers attempt a kill rather than silently skip)
        return True


def _kill_pid(pid: int) -> None:
    try:
        if sys.platform == "win32":
            # Step 1 — ask the process to shut down gracefully.
            # CTRL_BREAK_EVENT is delivered to every process in the group
            # (the group was created with CREATE_NEW_PROCESS_GROUP in dev_up).
            # Python's asyncio/anyio event loop translates it to
            # KeyboardInterrupt -> task-group cancellation -> daemon.close().
            #
            # Use plain try/except rather than contextlib.suppress here:
            # on CPython 3.12 for Windows, os.kill(CTRL_BREAK_EVENT) can leak
            # an internal exception flag for WinError 87, which causes
            # suppress.__exit__ to raise SystemError even when OSError is
            # listed as a suppressed type.  A bare except clause clears it.
            try:  # noqa: SIM105
                os.kill(pid, signal.CTRL_BREAK_EVENT)
            except (OSError, PermissionError, SystemError):
                pass
            # Give the daemon up to 5 s to complete graceful teardown.
            for _ in range(50):
                time.sleep(0.1)
                if not _pid_alive(pid):
                    return
            # Step 2 — still alive: force-kill the whole process tree.
            subprocess.call(  # noqa: S603
                ["taskkill", "/F", "/T", "/PID", str(pid)],  # noqa: S607
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            # Poll until gone (up to 3 s) so callers see the true state.
            for _ in range(30):
                time.sleep(0.1)
                if not _pid_alive(pid):
                    return
        else:
            os.kill(pid, signal.SIGTERM)
            # Give the async daemon time to flush / close connections.
            # 2 s is long enough for anyio task-group teardown in practice.
            for _ in range(20):
                time.sleep(0.1)
                if not _pid_alive(pid):
                    return
            # Still alive after 2 s — escalate to SIGKILL.
            if _pid_alive(pid):
                os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
                time.sleep(0.5)
    except (ProcessLookupError, OSError):
        pass


def _port_in_use(port: int) -> bool:
    """Return True if something is already listening on *port* on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        try:
            s.connect(("127.0.0.1", port))
            return True
        except (ConnectionRefusedError, OSError):
            return False


def _port_owner(port: int) -> str:
    """Best-effort: return 'PID <n>' or '' if we can't determine the owner."""
    try:
        if sys.platform == "win32":
            out = subprocess.check_output(  # noqa: S603
                ["netstat", "-ano"],  # noqa: S607
                stderr=subprocess.DEVNULL,
                text=True,
            )
            for line in out.splitlines():
                parts = line.split()
                # TCP  0.0.0.0:PORT  ...  LISTENING  PID
                if len(parts) >= 5 and f":{port}" in parts[1]:
                    return f"PID {parts[-1]}"
        else:
            out = subprocess.check_output(  # noqa: S603
                ["lsof", "-ti", f"TCP:{port}"],  # noqa: S607
                stderr=subprocess.DEVNULL,
                text=True,
            )
            pid = out.strip().splitlines()[0] if out.strip() else ""
            return f"PID {pid}" if pid else ""
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        pass
    return ""


def _wait_for_port(port: int, timeout: float = 8.0, interval: float = 0.25) -> bool:
    """Poll until *port* on 127.0.0.1 accepts a connection or *timeout* elapses."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _port_in_use(port):
            return True
        time.sleep(interval)
    return False


def _run(cmd: list[str], cwd: Path, check: bool = True) -> int:
    """Run a command in-process (streaming output to terminal).

    Uses shell=True on Windows so .cmd/.bat wrappers (pnpm, node, etc.) resolve.
    """
    use_shell = platform.system() == "Windows"
    result = subprocess.run(cmd, cwd=cwd, shell=use_shell)  # noqa: S603
    if check and result.returncode != 0:
        raise typer.Exit(result.returncode)
    return result.returncode


# ── setup ─────────────────────────────────────────────────────────────────────


@dev_app.command("setup")
def dev_setup(
    force: Annotated[
        bool, typer.Option("--force", "-f", help="Regenerate keys even if they exist.")
    ] = False,
) -> None:
    """Generate dev key pairs, register allowed keys, and patch dev configs.

    Also patches Twitter/X transport credentials when the
    UMBRA_DEV_TWITTER_* env vars are set.
    """
    import base64
    import re

    root = _find_root()

    from umbra.core.crypto import KeyPair

    keys_dir = root / "keys"
    allowed_dir = keys_dir / "allowed"
    allowed_dir.mkdir(parents=True, exist_ok=True)

    # ── Server key ────────────────────────────────────────────────────────────
    server_key_path = keys_dir / "server.key"
    if server_key_path.exists() and not force:
        server_kp = KeyPair.load(server_key_path)
        console.print(f"[dim]server key  exists   -> {server_key_path.relative_to(root)}[/dim]")
    else:
        server_kp = KeyPair.generate_and_save(server_key_path)
        console.print(f"[green]server key  created  -> {server_key_path.relative_to(root)}[/green]")
    console.print(f"             fingerprint: [cyan]{server_kp.fingerprint}[/cyan]")

    # ── Client key ────────────────────────────────────────────────────────────
    client_key_path = keys_dir / "client.key"
    if client_key_path.exists() and not force:
        client_kp = KeyPair.load(client_key_path)
        console.print(f"[dim]client key  exists   -> {client_key_path.relative_to(root)}[/dim]")
    else:
        client_kp = KeyPair.generate_and_save(client_key_path)
        console.print(f"[green]client key  created  -> {client_key_path.relative_to(root)}[/green]")
    console.print(f"             fingerprint: [cyan]{client_kp.fingerprint}[/cyan]")

    # ── Register client public key ────────────────────────────────────────────
    client_pub_path = allowed_dir / "client.pub"
    client_pub_b64 = base64.b64encode(client_kp.public).decode()
    client_pub_path.write_text(f"base64:{client_pub_b64}\n", encoding="utf-8")
    console.print(f"[green]allowed key written  -> {client_pub_path.relative_to(root)}[/green]")

    # ── Patch server_public_key in dev-client.toml ────────────────────────────
    server_pub_b64 = base64.b64encode(server_kp.public).decode()
    client_cfg_path = root / "config" / "dev-client.toml"
    if client_cfg_path.exists():
        original = client_cfg_path.read_text(encoding="utf-8")
        patched = re.sub(
            r'^server_public_key\s*=\s*"[^"]*"',
            f'server_public_key = "base64:{server_pub_b64}"',
            original,
            flags=re.MULTILINE,
        )
        if patched != original:
            client_cfg_path.write_text(patched, encoding="utf-8")
            console.print("[green]dev-client.toml  updated server_public_key[/green]")
        else:
            console.print("[dim]dev-client.toml  server_public_key already current[/dim]")

    # ── State directories ─────────────────────────────────────────────────────
    # Create all session-state directories up front so transport daemons don't
    # crash on first start because the directory doesn't exist yet.
    _STATE_DIRS = [
        "state/twitter-server",
        "state/twitter-client",
        "state/whatsapp-server",
        "state/whatsapp-client",
        "state/messenger-server",
        "state/messenger-client",
        "state/instagram-server",
        "state/instagram-client",
    ]
    for d in _STATE_DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
    console.print(f"[green]state dirs   created  -> state/*[/green]  ({len(_STATE_DIRS)} dirs)")

    # ── Social-transport credentials ──────────────────────────────────────────
    _setup_twitter_credentials(root)
    _setup_whatsapp_credentials(root)
    _setup_messenger_credentials(root)
    _setup_instagram_credentials(root)

    # ── pre-commit hooks ──────────────────────────────────────────────────────
    console.print()
    try:
        _uv = shutil.which("uv") or sys.executable
        # Install standard hooks (pre-commit, pre-push, …)
        subprocess.run(  # noqa: S603
            [_uv, "run", "pre-commit", "install", "--install-hooks"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        # Install the commit-msg hook that enforces Conventional Commits via commitizen
        subprocess.run(  # noqa: S603
            [_uv, "run", "pre-commit", "install", "--hook-type", "commit-msg"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        console.print("[green]pre-commit hooks installed (incl. commit-msg)[/green]")
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        console.print(f"[yellow]pre-commit install skipped: {exc}[/yellow]")

    console.print()
    console.print("[bold green]Setup complete.[/bold green]")
    console.print()
    console.print("[bold]Port assignments:[/bold]")
    console.print("  Tunnel server   [cyan]0.0.0.0:9000[/cyan]          (Noise IK listener)")
    console.print("  SOCKS5 proxy    [cyan]127.0.0.1:1080[/cyan]")
    console.print("  HTTP proxy      [cyan]127.0.0.1:8080[/cyan]")
    console.print("  Server API      [cyan]http://127.0.0.1:8081/docs[/cyan]")
    console.print("  Client API      [cyan]http://127.0.0.1:8082/docs[/cyan]")
    console.print("  Server metrics  [cyan]http://127.0.0.1:9100/metrics[/cyan]")
    console.print("  Client metrics  [cyan]http://127.0.0.1:9101/metrics[/cyan]")
    console.print("  Web dashboard   [cyan]http://localhost:3000[/cyan]")
    console.print()
    console.print("Start the dev stack:")
    console.print("  [cyan]umbra dev up[/cyan]")


def _set_toml_field(text: str, key: str, value: str | bool) -> str:
    import re

    if isinstance(value, bool):
        replacement = f"{key} = {'true' if value else 'false'}"
        pattern = rf"(?m)^({re.escape(key)}\s*=\s*)(?:true|false)"
    else:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        replacement = f'{key} = "{escaped}"'
        pattern = rf'(?m)^({re.escape(key)}\s*=\s*)"[^"]*"'
    return re.sub(pattern, replacement, text)


def _patch_toml(cfg_path: Path, fields: dict[str, str | bool]) -> bool:
    if not cfg_path.exists():
        return False
    original = cfg_path.read_text(encoding="utf-8")
    text = original
    for key, value in fields.items():
        text = _set_toml_field(text, key, value)
    if text != original:
        cfg_path.write_text(text, encoding="utf-8")
        return True
    return False


def _setup_whatsapp_credentials(root: Path) -> None:
    """Patch WhatsApp phone numbers from UMBRA_DEV_WHATSAPP_* env vars."""
    s_phone = os.environ.get("UMBRA_DEV_WHATSAPP_SERVER_PHONE", "")
    c_phone = os.environ.get("UMBRA_DEV_WHATSAPP_CLIENT_PHONE", "")

    console.print()
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"

    if s_phone:
        changed = _patch_toml(server_cfg, {"phone": s_phone})
        console.print(
            f"[green]whatsapp server  {'updated' if changed else 'already current'} "
            f"(phone: {s_phone})[/green]"
        )
    else:
        console.print(
            "[dim]whatsapp server  disabled — set UMBRA_DEV_WHATSAPP_SERVER_PHONE to enable[/dim]"
        )

    if c_phone:
        changed = _patch_toml(client_cfg, {"phone": c_phone})
        console.print(
            f"[green]whatsapp client  {'updated' if changed else 'already current'} "
            f"(phone: {c_phone})[/green]"
        )
    else:
        console.print(
            "[dim]whatsapp client  disabled — set UMBRA_DEV_WHATSAPP_CLIENT_PHONE to enable[/dim]"
        )


def _setup_messenger_credentials(root: Path) -> None:
    """Patch Messenger credentials from UMBRA_DEV_MESSENGER_* env vars."""
    s_user = os.environ.get("UMBRA_DEV_MESSENGER_SERVER_USERNAME", "")
    s_pass = os.environ.get("UMBRA_DEV_MESSENGER_SERVER_PASSWORD", "")
    c_user = os.environ.get("UMBRA_DEV_MESSENGER_CLIENT_USERNAME", "")
    c_pass = os.environ.get("UMBRA_DEV_MESSENGER_CLIENT_PASSWORD", "")

    console.print()
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"

    if s_user and s_pass:
        changed = _patch_toml(server_cfg, {"enabled": True, "username": s_user, "password": s_pass})
        console.print(
            f"[green]messenger server  {'updated' if changed else 'already current'} "
            f"(user: {s_user})[/green]"
        )
    else:
        missing = [
            v
            for v, val in [
                ("UMBRA_DEV_MESSENGER_SERVER_USERNAME", s_user),
                ("UMBRA_DEV_MESSENGER_SERVER_PASSWORD", s_pass),
            ]
            if not val
        ]
        console.print(f"[dim]messenger server  disabled — set {', '.join(missing)} to enable[/dim]")

    if c_user and c_pass:
        changed = _patch_toml(client_cfg, {"enabled": True, "username": c_user, "password": c_pass})
        console.print(
            f"[green]messenger client  {'updated' if changed else 'already current'} "
            f"(user: {c_user})[/green]"
        )
    else:
        missing_c = [
            v
            for v, val in [
                ("UMBRA_DEV_MESSENGER_CLIENT_USERNAME", c_user),
                ("UMBRA_DEV_MESSENGER_CLIENT_PASSWORD", c_pass),
            ]
            if not val
        ]
        console.print(
            f"[dim]messenger client  disabled — set {', '.join(missing_c)} to enable[/dim]"
        )


def _setup_instagram_credentials(root: Path) -> None:
    """Patch Instagram credentials from UMBRA_DEV_INSTAGRAM_* env vars."""
    s_user = os.environ.get("UMBRA_DEV_INSTAGRAM_SERVER_USERNAME", "")
    s_pass = os.environ.get("UMBRA_DEV_INSTAGRAM_SERVER_PASSWORD", "")
    c_user = os.environ.get("UMBRA_DEV_INSTAGRAM_CLIENT_USERNAME", "")
    c_pass = os.environ.get("UMBRA_DEV_INSTAGRAM_CLIENT_PASSWORD", "")

    console.print()
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"

    if s_user and s_pass:
        changed = _patch_toml(server_cfg, {"enabled": True, "username": s_user, "password": s_pass})
        console.print(
            f"[green]instagram server  {'updated' if changed else 'already current'} "
            f"(user: @{s_user})[/green]"
        )
    else:
        missing = [
            v
            for v, val in [
                ("UMBRA_DEV_INSTAGRAM_SERVER_USERNAME", s_user),
                ("UMBRA_DEV_INSTAGRAM_SERVER_PASSWORD", s_pass),
            ]
            if not val
        ]
        console.print(f"[dim]instagram server  disabled — set {', '.join(missing)} to enable[/dim]")

    if c_user and c_pass:
        changed = _patch_toml(client_cfg, {"enabled": True, "username": c_user, "password": c_pass})
        console.print(
            f"[green]instagram client  {'updated' if changed else 'already current'} "
            f"(user: @{c_user})[/green]"
        )
    else:
        missing_c = [
            v
            for v, val in [
                ("UMBRA_DEV_INSTAGRAM_CLIENT_USERNAME", c_user),
                ("UMBRA_DEV_INSTAGRAM_CLIENT_PASSWORD", c_pass),
            ]
            if not val
        ]
        console.print(
            f"[dim]instagram client  disabled — set {', '.join(missing_c)} to enable[/dim]"
        )


def _setup_twitter_credentials(root: Path) -> None:
    c_user = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_USERNAME", "")
    c_email = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_EMAIL", "")
    c_pass = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_PASSWORD", "")
    c_peer_id = os.environ.get("UMBRA_DEV_TWITTER_CLIENT_PEER_ID", "")
    s_user = os.environ.get("UMBRA_DEV_TWITTER_SERVER_USERNAME", "")
    s_email = os.environ.get("UMBRA_DEV_TWITTER_SERVER_EMAIL", "")
    s_pass = os.environ.get("UMBRA_DEV_TWITTER_SERVER_PASSWORD", "")

    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"

    console.print()
    # Client twitter
    if c_user and c_pass and c_peer_id:
        fields: dict[str, str | bool] = {
            "enabled": True,
            "username": c_user,
            "password": c_pass,
            "address": c_peer_id,
        }
        if c_email:
            fields["email"] = c_email
        changed = _patch_toml(client_cfg, fields)
        _status = "updated" if changed else "already current"
        console.print(f"[green]twitter client  {_status} (user: @{c_user})[/green]")
    else:
        missing = [
            v
            for v, val in [
                ("UMBRA_DEV_TWITTER_CLIENT_USERNAME", c_user),
                ("UMBRA_DEV_TWITTER_CLIENT_PASSWORD", c_pass),
                ("UMBRA_DEV_TWITTER_CLIENT_PEER_ID", c_peer_id),
            ]
            if not val
        ]
        console.print(f"[dim]twitter client  disabled — set {', '.join(missing)} to enable[/dim]")

    # Server twitter
    if s_user and s_pass:
        s_fields: dict[str, str | bool] = {
            "enabled": True,
            "username": s_user,
            "password": s_pass,
        }
        if s_email:
            s_fields["email"] = s_email
        changed = _patch_toml(server_cfg, s_fields)
        _status_s = "updated" if changed else "already current"
        console.print(f"[green]twitter server  {_status_s} (user: @{s_user})[/green]")
    else:
        missing_s = [
            v
            for v, val in [
                ("UMBRA_DEV_TWITTER_SERVER_USERNAME", s_user),
                ("UMBRA_DEV_TWITTER_SERVER_PASSWORD", s_pass),
            ]
            if not val
        ]
        console.print(f"[dim]twitter server  disabled — set {', '.join(missing_s)} to enable[/dim]")


# ── up ────────────────────────────────────────────────────────────────────────


@dev_app.command("up")
def dev_up(
    component: Annotated[
        str,
        typer.Option("--component", "-c", help="Component(s) to start: server|client|api|web|all"),
    ] = "all",
    setup: Annotated[
        bool, typer.Option("--setup", "-s", help="Run 'dev setup' first if keys are missing.")
    ] = True,
    follow: Annotated[
        bool,
        typer.Option("--follow", "-f", help="Follow combined logs immediately after starting."),
    ] = False,
    lines: Annotated[
        int,
        typer.Option("--lines", "-n", help="Historical lines per component when --follow is set."),
    ] = 20,
    watch: Annotated[
        bool,
        typer.Option(
            "--watch/--no-watch",
            help=(
                "Watch Python files under packages/**/src/** and auto-restart "
                "server+client on changes (enabled by default)."
            ),
        ),
    ] = True,
) -> None:
    """Start dev stack components as background processes.

    Logs are written to .umbra-dev-logs/<component>.log.
    Use 'umbra dev logs' to follow combined output, or pass --follow/-f to
    tail logs immediately after the stack starts.
    Use 'umbra dev down' to stop everything.
    """
    root = _find_root()
    log_dir = root / _DEV_LOG_DIR
    log_dir.mkdir(exist_ok=True)

    # Auto-setup if keys are missing
    if setup and not (root / "keys" / "server.key").exists():
        console.print("[yellow]Keys not found — running setup first...[/yellow]")
        dev_setup()
        console.print()

    # Sync the venv once before starting any components.  This avoids a
    # Windows race condition where two concurrent `uv run` invocations both
    # try to overwrite umbra.exe ("Access is denied" / os error 5).  The
    # component commands use `--no-sync` so they never trigger a reinstall.
    #
    # Output is suppressed: on a rapid down→up the running umbra.exe holds
    # the file lock; uv prints an error but the sync is safe to skip because
    # every component uses --no-sync anyway.
    use_shell = platform.system() == "Windows"
    _sync_result = subprocess.run(  # noqa: S603
        ["uv", "sync"],  # noqa: S607
        cwd=root,
        shell=use_shell,
        capture_output=True,
    )
    if _sync_result.returncode != 0:
        _sync_stderr = _sync_result.stderr.decode(errors="replace")
        # "os error 32" (Windows file lock) and "os error 5" (access denied)
        # are harmless — the existing venv is intact and --no-sync is used.
        if "os error 32" not in _sync_stderr and "os error 5" not in _sync_stderr:
            err_console.print(
                f"[yellow]Warning: uv sync failed (exit {_sync_result.returncode}). "
                "The venv may be stale — run [cyan]uv sync[/cyan] manually if needed.[/yellow]"
            )

    state = _load_state(root)

    components_to_start = (
        list(_COMPONENTS.keys())
        if component == "all"
        else [c.strip() for c in component.split(",")]
    )

    # Ensure JS dependencies are installed before starting the web component.
    if "web" in components_to_start:
        console.print("[dim]Installing JS dependencies...[/dim]", end=" ")
        _run(["pnpm", "install"], cwd=root, check=False)
        console.print("[dim]done[/dim]")

    for name in components_to_start:
        if name not in _COMPONENTS:
            err_console.print(f"Unknown component: {name!r}. Choose from: {', '.join(_COMPONENTS)}")
            raise typer.Exit(1)

        _start_component(root, state, name, reload=watch)

    console.print()
    console.print("[bold]Dev stack endpoints:[/bold]")
    console.print("  Tunnel server    :9000")
    console.print("  SOCKS5 proxy     127.0.0.1:1080")
    console.print("  HTTP proxy       127.0.0.1:8080")
    console.print("  Server REST API  [cyan]http://127.0.0.1:8081/docs[/cyan]  (mode: server)")
    console.print("  Client REST API  [cyan]http://127.0.0.1:8082/docs[/cyan]  (mode: client)")
    console.print("  Web dashboard    [cyan]http://localhost:3000[/cyan]")
    console.print()
    console.print("[dim]  Dashboard defaults to the server view (:8081).[/dim]")
    console.print(
        "[dim]  Use the endpoint switcher in the sidebar to switch to :8082 (client view).[/dim]"
    )
    console.print()
    console.print(
        "Follow logs:   [cyan]umbra dev logs[/cyan]  (all)  "
        "or  [cyan]umbra dev logs server,client[/cyan]"
    )
    console.print(
        "Status:        [cyan]umbra status[/cyan]  or  [cyan]umbra status --role client[/cyan]"
    )
    console.print("Stop:          [cyan]umbra dev down[/cyan]")
    console.print(
        f"Auto-reload:   [{'green' if watch else 'yellow'}]{'enabled' if watch else 'disabled'}"
        f"[/{'green' if watch else 'yellow'}]  "
        f"([dim]--reload via hupper[/dim] -> server + client)"
    )

    if follow:
        console.print()
        dev_logs(component=component, follow=True, lines=lines, no_prefix=False)


# ── down ──────────────────────────────────────────────────────────────────────


@dev_app.command("down")
def dev_down(
    component: Annotated[
        str,
        typer.Option("--component", "-c", help="Component(s) to stop — default: all"),
    ] = "all",
) -> None:
    """Stop running dev stack processes."""
    root = _find_root()
    state = _load_state(root)

    # Auto-prune entries for processes that already exited.
    stale = [
        k for k, v in state.items() if not k.startswith("_") and not _pid_alive(v.get("pid", -1))
    ]
    for k in stale:
        del state[k]
    if stale:
        _save_state(root, state)
        console.print(f"[dim]Pruned stale entries: {', '.join(stale)}[/dim]")

    if not state:
        console.print("[yellow]No dev processes running. Nothing to stop.[/yellow]")
        return

    targets = (
        [k for k in state if not k.startswith("_")]
        if component == "all"
        else [c.strip() for c in component.split(",")]
    )

    # Stop all targets in parallel for faster teardown.
    threads = [
        threading.Thread(target=_stop_component, args=(root, state, name), daemon=True)
        for name in targets
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


# ── ps ────────────────────────────────────────────────────────────────────────


@dev_app.command("ps")
def dev_ps() -> None:
    """Show status of all tracked dev processes."""
    root = _find_root()
    state = _load_state(root)

    if not state:
        console.print("[dim]No dev processes tracked. Run 'umbra dev up' to start.[/dim]")
        return

    table = Table(title="Dev Processes")
    table.add_column("Component", style="cyan")
    table.add_column("PID", justify="right")
    table.add_column("Status")
    table.add_column("Port", justify="right")
    table.add_column("API Port", justify="right")
    table.add_column("Log")

    all_names = list(_COMPONENTS.keys())
    shown = set()
    stale_pids: list[str] = []

    for name in all_names:
        info = state.get(name)
        if info:
            pid = info.get("pid", -1)
            alive = _pid_alive(pid)
            primary_port: int = cast("int", _COMPONENTS[name]["port"])
            port_up = _port_in_use(primary_port) if alive else False
            if alive:
                status = (
                    "[green]running[/green]  [dim](port up)[/dim]"
                    if port_up
                    else "[green]running[/green]  [dim](starting…)[/dim]"
                )
            else:
                status = "[red]dead[/red]"
                stale_pids.append(name)
            port = str(primary_port)
            api_port = (
                str(_COMPONENTS[name]["api_port"]) if _COMPONENTS[name].get("api_port") else "—"
            )
            table.add_row(name, str(pid), status, port, api_port, info.get("log", "—"))
            shown.add(name)

    # Components not tracked at all
    for name in all_names:
        if name not in shown:
            api_port = (
                str(_COMPONENTS[name]["api_port"]) if _COMPONENTS[name].get("api_port") else "—"
            )
            table.add_row(
                name, "—", "[dim]not started[/dim]", str(_COMPONENTS[name]["port"]), api_port, "—"
            )

    console.print(table)

    if stale_pids:
        console.print(
            f"[dim]Tip: run [cyan]umbra dev down[/cyan] to clean up stale entries: "
            f"{', '.join(stale_pids)}[/dim]"
        )


# ── logs ──────────────────────────────────────────────────────────────────────

# Per-component prefix colours (Rich markup colour names)
_LOG_COLORS: dict[str, str] = {
    "server": "cyan",
    "client": "green",
    "web": "magenta",
}

# Maps dev component names to their TOML config files (relative to workspace root).
_DEV_COMPONENT_CONFIGS: dict[str, str] = {
    "server": "config/dev-server.toml",
    "client": "config/dev-client.toml",
}

# Colour map for structured log levels.
_LEVEL_COLORS: dict[str, str] = {
    "trace": "dim",
    "debug": "dim",
    "info": "cyan",
    "warning": "yellow",
    "warn": "yellow",
    "error": "red",
    "critical": "bold red",
}

# Matches the level token printed by structlog's ConsoleRenderer: e.g. [info     ]
_LOG_LEVEL_RE = re.compile(r"\[(trace|debug|info|warning|warn|error|critical)\s*\]", re.IGNORECASE)

# ANSI escape sequences that may appear in raw log file content.
_LOG_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mGKHFACBDJsurSTLMlhp]")


def _sanitize_line(line: str) -> str:
    """Strip ANSI escape sequences and escape Rich markup from a log line."""
    return _markup_escape(_LOG_ANSI_RE.sub("", line))


def _tail_file_into_queue(
    name: str,
    log_file: Path,
    q: queue.Queue[tuple[str, str] | None],
    lines: int,
    stop: threading.Event,
) -> None:
    """Read the last *lines* of *log_file*, then stream new lines into *q*.

    Each item pushed is ``(component_name, line_text)``.
    """
    try:
        with open(log_file, encoding="utf-8", errors="replace") as f:
            content = f.read().splitlines()
            for line in content[-lines:]:
                q.put((name, line))
            while not stop.is_set():
                line = f.readline()
                if line:
                    q.put((name, line.rstrip("\n")))
                else:
                    time.sleep(0.15)
    except OSError:
        pass


def _print_log_line(
    name: str,
    raw_line: str,
    prefix_color: str,
    no_prefix: bool,
    use_color: bool,
    label_width: int = 8,
) -> None:
    """Render one log line to the terminal with optional component prefix and level colour."""
    clean = _sanitize_line(raw_line)
    if use_color:
        m = _LOG_LEVEL_RE.search(clean)
        line_color = _LEVEL_COLORS.get(m.group(1).lower(), "") if m else ""
        prefix = "" if no_prefix else f"[{prefix_color}]{name:<{label_width}}[/{prefix_color}] │ "
        if line_color:
            console.print(f"{prefix}[{line_color}]{clean}[/{line_color}]")
        else:
            console.print(f"{prefix}{clean}")
    else:
        # Non-TTY: emit plain bytes so pipes/files stay clean.
        prefix = "" if no_prefix else f"{name:<{label_width}} │ "
        sys.stdout.write(f"{prefix}{clean}\n")
        sys.stdout.flush()


def _resolve_log_file_for_component(root: Path, name: str) -> Path | None:
    """Return the best log file path for a dev component.

    Priority:
    1. ``general.log.file`` in the component's TOML config (config-driven, clean).
    2. ``.umbra-dev-logs/<name>.log`` fallback (subprocess capture or web).
    """
    cfg_rel = _DEV_COMPONENT_CONFIGS.get(name)
    if cfg_rel:
        cfg_path = root / cfg_rel
        if cfg_path.exists():
            with contextlib.suppress(Exception):
                from umbra.common.config import UmbraConfig

                cfg = UmbraConfig.from_toml(cfg_path)
                if cfg.general.log.file:
                    candidate = Path(cfg.general.log.file)
                    if not candidate.is_absolute():
                        candidate = root / candidate
                    return candidate
    # Fallback: .umbra-dev-logs/<name>.log (always used for web)
    fallback = root / _DEV_LOG_DIR / f"{name}.log"
    return fallback if fallback.exists() else None


def _follow_log_files(
    targets: list[tuple[str, Path]],
    lines: int = 50,
    follow: bool = True,
    no_prefix: bool = False,
) -> None:
    """Display and optionally follow one or more log files, merged into one stream.

    This is the shared engine used by both ``umbra dev logs`` and ``umbra logs``.
    Output is coloured only when the terminal is an interactive TTY; redirected
    output is always plain text.
    """
    use_color = console.is_terminal

    # Simple case: single file, no follow — read and exit.
    if not follow and len(targets) == 1:
        name, lf = targets[0]
        try:
            content = lf.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            err_console.print(f"Cannot read {lf}: {exc}")
            return
        color = _LOG_COLORS.get(name, "white")
        for line in content[-lines:]:
            _print_log_line(name, line, color, no_prefix, use_color)
        return

    # Multi-file or follow: merge streams via queue + daemon threads.
    log_q: queue.Queue[tuple[str, str] | None] = queue.Queue()
    stop_event = threading.Event()

    threads: list[threading.Thread] = []
    for name, lf in targets:
        t = threading.Thread(
            target=_tail_file_into_queue,
            args=(name, lf, log_q, lines, stop_event),
            daemon=True,
        )
        t.start()
        threads.append(t)

    label_width = max(len(n) for n, _ in targets)
    if follow:
        sources = ", ".join(n for n, _ in targets)
        console.print(f"[dim]--- following: {sources}  │  Ctrl+C to stop ---[/dim]")

    try:
        while True:
            try:
                item = log_q.get(timeout=0.3)
            except queue.Empty:
                if not follow:
                    # Drain any remaining buffered lines and exit.
                    while not log_q.empty():
                        remaining = log_q.get_nowait()
                        if remaining is None:
                            break
                        rname, rline = remaining
                        rcolor = _LOG_COLORS.get(rname, "white")
                        _print_log_line(rname, rline, rcolor, no_prefix, use_color, label_width)
                    break
                continue
            if item is None:
                break
            name, line = item
            color = _LOG_COLORS.get(name, "white")
            _print_log_line(name, line, color, no_prefix, use_color, label_width)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        # Give threads a short window to finish cleanly before the process exits.
        for t in threads:
            t.join(timeout=0.5)


@dev_app.command("logs")
def dev_logs(
    component: Annotated[
        str,
        typer.Argument(
            help=(
                "Component(s) to tail: server|client|web|all, "
                "or comma-separated list. Defaults to server."
            )
        ),
    ] = "server",
    follow: Annotated[
        bool, typer.Option("--follow", "-f", help="Follow (tail -f) the log.")
    ] = True,
    lines: Annotated[
        int, typer.Option("--lines", "-n", help="Number of historical lines to show per component.")
    ] = 50,
    no_prefix: Annotated[
        bool, typer.Option("--no-prefix", help="Omit the component-name prefix from each line.")
    ] = False,
) -> None:
    """Tail logs from one or more dev components, merged into a single stream.

    Log file paths are read from each component's TOML config (general.log.file).
    Falls back to .umbra-dev-logs/<component>.log for web or unconfigured components.

    This command is an alias for 'umbra logs' targeting the dev stack configs.

    Examples::

      umbra dev logs            # follow server log (default)
      umbra dev logs client     # follow client log
      umbra dev logs all        # follow server + client + web merged
      umbra dev logs server,web # follow specific components
      umbra dev logs -n 100     # show last 100 historical lines then follow
      umbra dev logs --no-follow server  # dump and exit
    """
    root = _find_root()

    # Resolve component list.
    if component == "all":
        target_names = list(_COMPONENTS.keys())
    else:
        target_names = [c.strip() for c in component.split(",")]
        for name in target_names:
            if name not in _COMPONENTS:
                err_console.print(
                    f"Unknown component: {name!r}. Choose from: {', '.join(_COMPONENTS)}"
                )
                raise typer.Exit(1)

    # Resolve log file for each component.
    targets: list[tuple[str, Path]] = []
    for name in target_names:
        lf = _resolve_log_file_for_component(root, name)
        if lf and lf.exists():
            targets.append((name, lf))
        else:
            hint = (
                "configure general.log.file in the component config and run 'umbra dev up'"
                if name in _DEV_COMPONENT_CONFIGS
                else "run 'umbra dev up' first"
            )
            console.print(f"[dim]{name}: no log file found — skipping ({hint})[/dim]")

    if not targets:
        err_console.print(
            "No log files found. Run 'umbra dev up' to start the stack, "
            "or set general.log.file in your dev config."
        )
        raise typer.Exit(1)

    _follow_log_files(targets, lines=lines, follow=follow, no_prefix=no_prefix)


# ── test ──────────────────────────────────────────────────────────────────────


@dev_app.command("test")
def dev_test(
    unit: Annotated[bool, typer.Option("--unit", "-u", help="Run only unit tests.")] = False,
    integration: Annotated[
        bool, typer.Option("--integration", "-i", help="Run only integration tests.")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Verbose output.")] = False,
    extra: Annotated[list[str] | None, typer.Argument(help="Extra args passed to pytest.")] = None,
) -> None:
    """Run the test suite via pytest.

    Examples:
      umbra dev test                   # all tests
      umbra dev test --unit            # unit tests only
      umbra dev test --integration     # integration tests only
      umbra dev test -v -- -k tcp      # verbose, filter by name
    """
    root = _find_root()
    cmd = ["uv", "run", "pytest"]

    if unit and not integration:
        cmd.append("tests/unit/")
    elif integration and not unit:
        cmd.append("tests/integration/")
    else:
        cmd.append("tests/")

    cmd.extend(["-q"] if not verbose else ["-v"])
    if extra:
        cmd.extend(extra)

    console.print(f"[cyan]Running:[/cyan] {' '.join(cmd)}")
    _run(cmd, cwd=root, check=False)


# ── lint ──────────────────────────────────────────────────────────────────────


@dev_app.command("lint")
def dev_lint(
    fix: Annotated[bool, typer.Option("--fix", help="Auto-fix issues where possible.")] = False,
) -> None:
    """Run ruff linter and formatter check."""
    root = _find_root()
    errors = 0

    check_cmd = ["uv", "run", "ruff", "check"] + (["--fix"] if fix else []) + ["."]
    console.print(f"[cyan]ruff check[/cyan] {'(fixing)' if fix else ''}")
    errors += _run(check_cmd, cwd=root, check=False)

    fmt_cmd = ["uv", "run", "ruff", "format"] + ([] if fix else ["--check"]) + ["."]
    console.print(f"[cyan]ruff format[/cyan] {'(fixing)' if fix else '(check)'}")
    errors += _run(fmt_cmd, cwd=root, check=False)

    if errors:
        raise typer.Exit(1)
    console.print("[green]✓ No lint issues[/green]")


# ── typecheck ─────────────────────────────────────────────────────────────────


@dev_app.command("typecheck")
def dev_typecheck(
    python_only: Annotated[bool, typer.Option("--python", help="Only run mypy.")] = False,
    ts_only: Annotated[bool, typer.Option("--ts", help="Only run tsc.")] = False,
) -> None:
    """Run mypy (Python) and tsc (TypeScript) type checks."""
    root = _find_root()
    errors = 0

    if not ts_only:
        console.print("[cyan]mypy --strict packages/[/cyan]")
        errors += _run(["uv", "run", "mypy", "--strict", "packages/"], cwd=root, check=False)

    if not python_only:
        web_dir = root / "packages" / "umbra-web"
        if web_dir.exists():
            console.print("[cyan]tsc --noEmit (umbra-web)[/cyan]")
            errors += _run(["pnpm", "--filter", "umbra-web", "type-check"], cwd=root, check=False)

    if errors:
        raise typer.Exit(1)
    console.print("[green]✓ Type checks passed[/green]")


# ── build ─────────────────────────────────────────────────────────────────────


@dev_app.command("build")
def dev_build(
    python_only: Annotated[
        bool, typer.Option("--python", help="Only sync Python packages.")
    ] = False,
    web_only: Annotated[bool, typer.Option("--web", help="Only build the web dashboard.")] = False,
    production: Annotated[
        bool, typer.Option("--prod", help="Build web in production mode.")
    ] = False,
) -> None:
    """Install/sync all dependencies and (optionally) build the web dashboard.

    In production mode (--prod) Next.js is built with 'next build'.
    """
    root = _find_root()
    errors = 0

    if not web_only:
        console.print("[cyan]uv sync[/cyan]  (sync all Python workspace packages)")
        rc = _run(["uv", "sync"], cwd=root, check=False)
        if rc != 0:
            console.print(
                f"[yellow]uv sync exited with an error (exit {rc}). "
                "If umbra.exe is locked because this CLI is running, "
                "re-run from a plain terminal: [cyan]uv sync[/cyan][/yellow]"
            )
        errors += rc

    if not python_only:
        web_dir = root / "packages" / "umbra-web"
        if web_dir.exists():
            console.print("[cyan]pnpm install[/cyan]")
            errors += _run(["pnpm", "install"], cwd=root, check=False)
            if production:
                console.print("[cyan]pnpm --filter umbra-web build[/cyan]")
                errors += _run(["pnpm", "--filter", "umbra-web", "build"], cwd=root, check=False)
        else:
            console.print("[dim]web package not found — skipping pnpm[/dim]")

    if errors:
        raise typer.Exit(1)
    console.print("[green]✓ Build complete[/green]")


# ── doctor ────────────────────────────────────────────────────────────────────


@dev_app.command("doctor")
def dev_doctor() -> None:
    """Check that all required tools and dependencies are available."""
    checks: list[tuple[str, str | None]] = [
        ("uv", shutil.which("uv")),
        ("python", shutil.which("python") or shutil.which("python3")),
        ("pnpm", shutil.which("pnpm")),
        ("node", shutil.which("node")),
        ("docker", shutil.which("docker")),
    ]

    root = _find_root()
    bridge_js = (
        root / "packages" / "umbra-transport-social" / "bridge" / "whatsapp" / "dist" / "bridge.js"
    )

    key_checks: list[tuple[str, bool]] = [
        ("keys/server.key", (root / "keys" / "server.key").exists()),
        ("keys/client.key", (root / "keys" / "client.key").exists()),
        ("keys/allowed/client.pub", (root / "keys" / "allowed" / "client.pub").exists()),
        ("config/dev-server.toml", (root / "config" / "dev-server.toml").exists()),
        ("config/dev-client.toml", (root / "config" / "dev-client.toml").exists()),
        (
            "state dirs (8)",
            all(
                (root / d).is_dir()
                for d in [
                    "state/twitter-server",
                    "state/twitter-client",
                    "state/whatsapp-server",
                    "state/whatsapp-client",
                    "state/messenger-server",
                    "state/messenger-client",
                    "state/instagram-server",
                    "state/instagram-client",
                ]
            ),
        ),
        ("whatsapp bridge.js (optional)", bridge_js.exists()),
    ]

    # Validate dev configs (TOML parse + Pydantic).
    config_checks: list[tuple[str, bool, str]] = []
    for cfg_name in ("dev-server.toml", "dev-client.toml"):
        cfg_path = root / "config" / cfg_name
        if cfg_path.exists():
            try:
                from umbra.common.config import UmbraConfig
                from umbra.common.errors import ConfigError

                UmbraConfig.from_toml(cfg_path)
                config_checks.append((f"config/{cfg_name} (valid)", True, ""))
            except (ConfigError, OSError, ValueError) as exc:
                config_checks.append((f"config/{cfg_name}", False, str(exc)[:80]))
        else:
            config_checks.append((f"config/{cfg_name}", False, "file not found"))

    table = Table(title="Umbra Dev Doctor")
    table.add_column("Check", style="cyan")
    table.add_column("Result")

    all_ok = True
    for name, path in checks:
        ok = path is not None
        all_ok = all_ok and ok
        table.add_row(f"tool: {name}", "[green]✓ found[/green]" if ok else "[red]✗ not found[/red]")

    for name, present in key_checks:
        # whatsapp bridge.js is optional; don't fail the overall check
        is_optional = "optional" in name
        if not is_optional:
            all_ok = all_ok and present
        if present:
            table.add_row(f"file: {name}", "[green]✓ exists[/green]")
        elif is_optional:
            table.add_row(f"file: {name}", "[dim]— not built (optional)[/dim]")
        else:
            table.add_row(f"file: {name}", "[yellow]⚠ missing[/yellow]")

    for cfg_label, ok, detail in config_checks:
        all_ok = all_ok and ok
        if ok:
            table.add_row(f"config: {cfg_label}", "[green]✓ valid[/green]")
        else:
            table.add_row(
                f"config: {cfg_label}",
                "[red]✗ invalid[/red]" + (f"  [dim]{detail}[/dim]" if detail else ""),
            )

    console.print(table)

    if not all_ok:
        console.print()
        console.print(
            "[yellow]Some checks failed. Run [cyan]umbra dev setup[/cyan] "
            "to generate missing keys.[/yellow]"
        )
    else:
        console.print("[green]All checks passed.[/green]")
