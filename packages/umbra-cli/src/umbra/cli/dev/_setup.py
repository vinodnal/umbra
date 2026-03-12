"""Workspace utilities and the ``umbra dev setup`` command."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from typing import Annotated

from rich.console import Console
import typer

from ._const import STATE_DIRS

console = Console()
err_console = Console(stderr=True, style="bold red")

# ── Workspace helpers ─────────────────────────────────────────────────────────


def find_root() -> Path:
    """Walk up from CWD to find the workspace root.

    The workspace root is the directory containing a ``pyproject.toml`` that
    includes ``[tool.uv.workspace]``.  Falls back to the ancestor of this
    file's package directory if the walk exhausts its search range.
    """
    candidate = Path.cwd()
    for _ in range(10):
        toml = candidate / "pyproject.toml"
        if toml.exists() and "[tool.uv.workspace]" in toml.read_text(encoding="utf-8"):
            return candidate
        parent = candidate.parent
        if parent == candidate:
            break
        candidate = parent
    # Fallback: six parents above this file = workspace root
    # (packages/umbra-cli/src/umbra/cli/dev/_setup.py → workspace)
    return Path(__file__).parents[6]


def run_cmd(cmd: list[str], cwd: Path, *, check: bool = True) -> int:
    """Run *cmd* in-process, streaming output directly to the terminal.

    Uses ``shell=True`` on Windows so ``.cmd`` / ``.bat`` wrappers (pnpm,
    node, etc.) resolve correctly.

    Returns the process exit code.  Raises :class:`typer.Exit` when *check*
    is True and the exit code is non-zero.
    """
    use_shell = platform.system() == "Windows"
    result = subprocess.run(cmd, cwd=cwd, shell=use_shell)  # noqa: S603
    if check and result.returncode != 0:
        raise typer.Exit(result.returncode)
    return result.returncode


# ── TOML helpers ──────────────────────────────────────────────────────────────


def set_toml_field(text: str, key: str, value: str | bool) -> str:
    """Replace a single ``key = value`` line in TOML *text*."""
    if isinstance(value, bool):
        replacement = f"{key} = {'true' if value else 'false'}"
        pattern = rf"(?m)^({re.escape(key)}\s*=\s*)(?:true|false)"
    else:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        replacement = f'{key} = "{escaped}"'
        pattern = rf'(?m)^({re.escape(key)}\s*=\s*)"[^"]*"'
    return re.sub(pattern, replacement, text)


def patch_toml(cfg_path: Path, fields: dict[str, str | bool]) -> bool:
    """In-place patch *fields* in a TOML file.  Returns True if the file changed."""
    if not cfg_path.exists():
        return False
    original = cfg_path.read_text(encoding="utf-8")
    text = original
    for key, value in fields.items():
        text = set_toml_field(text, key, value)
    if text != original:
        cfg_path.write_text(text, encoding="utf-8")
        return True
    return False


# ── Credential helpers ────────────────────────────────────────────────────────


def _setup_whatsapp_credentials(root: Path) -> None:
    """Patch WhatsApp phone numbers from ``UMBRA_DEV_WHATSAPP_*`` env vars."""
    s_phone = os.environ.get("UMBRA_DEV_WHATSAPP_SERVER_PHONE", "")
    c_phone = os.environ.get("UMBRA_DEV_WHATSAPP_CLIENT_PHONE", "")
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"
    console.print()
    if s_phone:
        changed = patch_toml(server_cfg, {"phone": s_phone})
        console.print(
            f"[green]whatsapp server  {'updated' if changed else 'already current'} "
            f"(phone: {s_phone})[/green]"
        )
    else:
        console.print(
            "[dim]whatsapp server  disabled — set UMBRA_DEV_WHATSAPP_SERVER_PHONE to enable[/dim]"
        )
    if c_phone:
        changed = patch_toml(client_cfg, {"phone": c_phone})
        console.print(
            f"[green]whatsapp client  {'updated' if changed else 'already current'} "
            f"(phone: {c_phone})[/green]"
        )
    else:
        console.print(
            "[dim]whatsapp client  disabled — set UMBRA_DEV_WHATSAPP_CLIENT_PHONE to enable[/dim]"
        )


def _setup_messenger_credentials(root: Path) -> None:
    """Patch Messenger credentials from ``UMBRA_DEV_MESSENGER_*`` env vars."""
    s_user = os.environ.get("UMBRA_DEV_MESSENGER_SERVER_USERNAME", "")
    s_pass = os.environ.get("UMBRA_DEV_MESSENGER_SERVER_PASSWORD", "")
    c_user = os.environ.get("UMBRA_DEV_MESSENGER_CLIENT_USERNAME", "")
    c_pass = os.environ.get("UMBRA_DEV_MESSENGER_CLIENT_PASSWORD", "")
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"
    console.print()
    if s_user and s_pass:
        changed = patch_toml(server_cfg, {"enabled": True, "username": s_user, "password": s_pass})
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
        changed = patch_toml(client_cfg, {"enabled": True, "username": c_user, "password": c_pass})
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
    """Patch Instagram credentials from ``UMBRA_DEV_INSTAGRAM_*`` env vars."""
    s_user = os.environ.get("UMBRA_DEV_INSTAGRAM_SERVER_USERNAME", "")
    s_pass = os.environ.get("UMBRA_DEV_INSTAGRAM_SERVER_PASSWORD", "")
    c_user = os.environ.get("UMBRA_DEV_INSTAGRAM_CLIENT_USERNAME", "")
    c_pass = os.environ.get("UMBRA_DEV_INSTAGRAM_CLIENT_PASSWORD", "")
    client_cfg = root / "config" / "dev-client.toml"
    server_cfg = root / "config" / "dev-server.toml"
    console.print()
    if s_user and s_pass:
        changed = patch_toml(server_cfg, {"enabled": True, "username": s_user, "password": s_pass})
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
        changed = patch_toml(client_cfg, {"enabled": True, "username": c_user, "password": c_pass})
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
    """Patch Twitter/X credentials from ``UMBRA_DEV_TWITTER_*`` env vars."""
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
    if c_user and c_pass and c_peer_id:
        fields: dict[str, str | bool] = {
            "enabled": True,
            "username": c_user,
            "password": c_pass,
            "address": c_peer_id,
        }
        if c_email:
            fields["email"] = c_email
        changed = patch_toml(client_cfg, fields)
        console.print(
            f"[green]twitter client  {'updated' if changed else 'already current'} "
            f"(user: @{c_user})[/green]"
        )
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
    if s_user and s_pass:
        s_fields: dict[str, str | bool] = {
            "enabled": True,
            "username": s_user,
            "password": s_pass,
        }
        if s_email:
            s_fields["email"] = s_email
        changed = patch_toml(server_cfg, s_fields)
        console.print(
            f"[green]twitter server  {'updated' if changed else 'already current'} "
            f"(user: @{s_user})[/green]"
        )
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


# ── setup command ─────────────────────────────────────────────────────────────


def register_setup(app: typer.Typer) -> None:
    """Register the ``dev setup`` command on *app*."""

    @app.command("setup")
    def dev_setup(
        force: Annotated[
            bool, typer.Option("--force", "-f", help="Regenerate keys even if they exist.")
        ] = False,
        skip_deps: Annotated[
            bool,
            typer.Option(
                "--skip-deps",
                help="Skip uv sync / pnpm install / PM2 install (useful in CI).",
            ),
        ] = False,
    ) -> None:
        """Bootstrap the development environment.

        Runs ``uv sync``, ``pnpm install``, installs PM2 globally if absent,
        installs pre-commit hooks, generates dev key pairs, registers allowed
        keys, and patches dev configs with credentials from ``UMBRA_DEV_*``
        env vars.

        Pass ``--force`` to regenerate keys even if they already exist.
        Pass ``--skip-deps`` to skip dependency installation (CI mode).
        """
        import base64

        root = find_root()

        if not skip_deps:
            # ── uv sync ───────────────────────────────────────────────────────
            console.print(
                "[bold]── Python deps ──────────────────────────────────────────────────────[/bold]"
            )
            _uv_bin = shutil.which("uv") or "uv"
            run_cmd([_uv_bin, "sync"], cwd=root)
            console.print()

            # ── Node.js / pnpm / PM2 ──────────────────────────────────────────
            console.print(
                "[bold]── Node.js / pnpm / PM2 ────────────────────────────────────────────[/bold]"
            )
            _use_shell = platform.system() == "Windows"
            node_bin = shutil.which("node")
            pnpm_bin = shutil.which("pnpm")
            if node_bin is None:
                console.print(
                    "  [yellow]node not found — install Node.js ≥ 20 LTS and re-run setup[/yellow]"
                )
            else:
                _nv = subprocess.run(  # noqa: S603
                    [node_bin, "--version"],
                    capture_output=True,
                    text=True,
                    shell=_use_shell,
                )
                _node_ver = _nv.stdout.strip().lstrip("v")
                _node_major = int(_node_ver.split(".")[0]) if _node_ver else 0
                if _node_major < 20:
                    console.print(
                        f"  [yellow]node {_node_ver} — upgrade to ≥ 20 LTS recommended[/yellow]"
                    )
                else:
                    console.print(f"  [green]node  {_node_ver}[/green]")

                if pnpm_bin is None:
                    console.print("  [yellow]pnpm not found — run: npm install -g pnpm[/yellow]")
                else:
                    run_cmd([pnpm_bin, "install"], cwd=root)
                    pm2_bin = shutil.which("pm2")
                    if pm2_bin is None:
                        console.print(
                            "  [dim]pm2 not found — installing globally with pnpm ...[/dim]"
                        )
                        run_cmd([pnpm_bin, "add", "-g", "pm2"], cwd=root)
                        console.print("  [green]pm2  installed[/green]")
                    else:
                        _pm2v = subprocess.run(  # noqa: S603
                            [pm2_bin, "--version"],
                            capture_output=True,
                            text=True,
                            shell=_use_shell,
                        )
                        console.print(f"  [green]pm2  {_pm2v.stdout.strip()}[/green]")
            console.print()

        # ── Keys & config ─────────────────────────────────────────────────────
        console.print(
            "[bold]── Keys & config ────────────────────────────────────────────────────[/bold]"
        )
        from umbra.core.crypto import KeyPair

        keys_dir = root / "keys"
        allowed_dir = keys_dir / "allowed"
        allowed_dir.mkdir(parents=True, exist_ok=True)

        # ── Server key ────────────────────────────────────────────────────────
        server_key_path = keys_dir / "server.key"
        if server_key_path.exists() and not force:
            server_kp = KeyPair.load(server_key_path)
            console.print(f"[dim]server key  exists   -> {server_key_path.relative_to(root)}[/dim]")
        else:
            server_kp = KeyPair.generate_and_save(server_key_path)
            console.print(
                f"[green]server key  created  -> {server_key_path.relative_to(root)}[/green]"
            )
        console.print(f"             fingerprint: [cyan]{server_kp.fingerprint}[/cyan]")

        # ── Client key ────────────────────────────────────────────────────────
        client_key_path = keys_dir / "client.key"
        if client_key_path.exists() and not force:
            client_kp = KeyPair.load(client_key_path)
            console.print(f"[dim]client key  exists   -> {client_key_path.relative_to(root)}[/dim]")
        else:
            client_kp = KeyPair.generate_and_save(client_key_path)
            console.print(
                f"[green]client key  created  -> {client_key_path.relative_to(root)}[/green]"
            )
        console.print(f"             fingerprint: [cyan]{client_kp.fingerprint}[/cyan]")

        # ── Register client public key ─────────────────────────────────────
        client_pub_path = allowed_dir / "client.pub"
        client_pub_b64 = base64.b64encode(client_kp.public).decode()
        client_pub_path.write_text(f"base64:{client_pub_b64}\n", encoding="utf-8")
        console.print(f"[green]allowed key written  -> {client_pub_path.relative_to(root)}[/green]")

        # ── Patch server_public_key in dev-client.toml ─────────────────────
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

        # ── State directories ─────────────────────────────────────────────
        for d in STATE_DIRS:
            (root / d).mkdir(parents=True, exist_ok=True)
        console.print(f"[green]state dirs   created  -> state/*[/green]  ({len(STATE_DIRS)} dirs)")

        # ── Social-transport credentials ──────────────────────────────────
        _setup_twitter_credentials(root)
        _setup_whatsapp_credentials(root)
        _setup_messenger_credentials(root)
        _setup_instagram_credentials(root)

        # ── pre-commit hooks ──────────────────────────────────────────────
        console.print()
        try:
            _uv = shutil.which("uv") or sys.executable
            subprocess.run(  # noqa: S603
                [_uv, "run", "pre-commit", "install", "--install-hooks"],
                cwd=root,
                check=True,
                capture_output=True,
            )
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
