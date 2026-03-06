"""Umbra CLI — typer + rich command line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich import print as rprint
from rich.console import Console
from rich.table import Table
import typer

from umbra.cli.dev import dev_app

app = typer.Typer(
    name="umbra",
    help="Umbra tunneling system — bypass censorship via social media transports.",
    no_args_is_help=True,
)
app.add_typer(dev_app, name="dev")

console = Console()
err_console = Console(stderr=True, style="bold red")


# ─── Helpers ───────────────────────────────────────────────────────────────────

_DEFAULT_SERVER_API = "http://127.0.0.1:8081"
_DEFAULT_CLIENT_API = "http://127.0.0.1:8082"


def _resolve_api_url(api_url: str, role: str) -> str:
    """Return the effective API URL, auto-picking default port from --role."""
    if role == "client" and api_url == _DEFAULT_SERVER_API:
        return _DEFAULT_CLIENT_API
    return api_url


# ─── Status ────────────────────────────────────────────────────────────────────


@app.command()
def status(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="Explicit API URL (overrides --role)."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Show current tunnel status."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.get(f"{url}/api/v1/status", timeout=5)
        data = r.json()
        _print_status(data, url)
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}. Is Umbra running?")
        raise typer.Exit(1)  # noqa: B904


def _fmt_bytes(n: object) -> str:
    """Format a byte count into a human-readable string."""
    try:
        v = int(n)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if v < 1024:
            return f"{v} {unit}" if unit == "B" else f"{v:.1f} {unit}"
        v //= 1024
    return f"{v:.1f} TB"


def _fmt_latency(ms: object) -> str:
    if ms is None or ms == "None":
        return "—"
    try:
        return f"{float(ms):.1f} ms"  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "—"


def _print_status(data: dict[str, Any], api_url: str = "") -> None:
    mode = data.get("mode", "server")
    mode_color = "blue" if mode == "server" else "green"
    rprint(f"[bold]Mode:[/bold]   [{mode_color}]{mode}[/{mode_color}]")
    rprint(f"[bold]State:[/bold]  {data.get('state', 'unknown')}")
    rprint(f"[bold]Uptime:[/bold] {data.get('uptime', '—')}")

    if mode == "client":
        rprint(f"[bold]SOCKS5 proxy:[/bold]    {data.get('socks_listen', '—')}")
        rprint(f"[bold]HTTP proxy:[/bold]      {data.get('http_listen', '—')}")
        rprint(f"[bold]Reconnects:[/bold]      {data.get('reconnect_attempts', 0)}")
        spk = data.get("server_peer_key_b64")
        if spk:
            rprint(f"[bold]Server peer key:[/bold] {spk[:48]}…")
    else:
        rprint(f"[bold]Active sessions:[/bold] {data.get('active_sessions', 0)}")

    rprint(f"[bold]Active streams:[/bold]  {data.get('active_streams', 0)}")

    transports = data.get("transports", [])
    if transports:
        table = Table(title="Transports")
        table.add_column("Name", style="cyan")
        table.add_column("Status")
        table.add_column("Sent", justify="right")
        table.add_column("Received", justify="right")
        table.add_column("Latency", justify="right")
        for t in transports:
            table.add_row(
                str(t.get("name", "?")),
                str(t.get("status", "?")),
                _fmt_bytes(t.get("bytes_sent", 0)),
                _fmt_bytes(t.get("bytes_received", 0)),
                _fmt_latency(t.get("latency_ms")),
            )
        console.print(table)

    if api_url:
        rprint(f"\n[dim]API: {api_url}[/dim]")


# ─── Start ─────────────────────────────────────────────────────────────────────


@app.command()
def start(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    mode: str = typer.Option("", "--mode", "-m", help="Override mode (client/server)."),
    daemon: bool = typer.Option(False, "--daemon", "-d", help="Run in background (daemon mode)."),
) -> None:
    """Start the Umbra tunnel (client or server based on config)."""
    import anyio

    from umbra.common.config import load_config_or_default

    cfg = load_config_or_default(config)
    actual_mode = mode or cfg.general.mode

    console.print(f"[green]Starting Umbra in {actual_mode!r} mode...[/green]")

    if actual_mode == "client":
        from umbra.client.daemon import ClientDaemon

        d = ClientDaemon.from_config(cfg)
        anyio.run(d.run)
    elif actual_mode == "server":
        from umbra.server.daemon import ServerDaemon

        d = ServerDaemon.from_config(cfg)  # type: ignore[assignment]
        anyio.run(d.run)
    else:
        err_console.print(f"Unknown mode: {actual_mode!r}")
        raise typer.Exit(1)


# ─── Stop ──────────────────────────────────────────────────────────────────────


@app.command()
def stop(
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="Explicit API URL (overrides --role)."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Stop the running Umbra daemon."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.post(f"{url}/api/v1/stop", timeout=5)
        if r.status_code == 200:
            console.print("[green]Umbra stopped.[/green]")
        else:
            err_console.print(f"Error: {r.text}")
            raise typer.Exit(1)
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}.")
        raise typer.Exit(1)  # noqa: B904


# ─── Config subcommands ────────────────────────────────────────────────────────

config_app = typer.Typer(help="Configuration management.")
app.add_typer(config_app, name="config")


@config_app.command("init")
def config_init(
    output: str = typer.Option("umbra.toml", "--output", "-o", help="Output file path."),
    overwrite: bool = typer.Option(False, "--overwrite", help="Overwrite existing file."),
) -> None:
    """Generate a sample umbra.toml config file."""
    from umbra.common.config import generate_sample_toml

    path = Path(output)
    if path.exists() and not overwrite:
        err_console.print(
            f"[yellow]{output!r} already exists. Use --overwrite to replace it.[/yellow]"
        )
        raise typer.Exit(1)

    path.write_text(generate_sample_toml(), encoding="utf-8")
    console.print(f"[green]Config written to {output!r}[/green]")
    console.print("Edit the file to configure your transport and keys.")


@config_app.command("validate")
def config_validate(
    config: str = typer.Argument("umbra.toml"),
) -> None:
    """Validate a config file against the Umbra schema."""
    from pydantic import ValidationError

    from umbra.common.config import UmbraConfig
    from umbra.common.errors import ConfigNotFoundError

    try:
        cfg = UmbraConfig.from_toml(config)
        console.print(f"[green]✓ Config {config!r} is valid[/green]")
        console.print(f"  Mode:   {cfg.general.mode}")
        console.print(f"  Transports: {list(cfg.transport.keys()) or '(none)'}")
    except ConfigNotFoundError:
        err_console.print(f"File not found: {config!r}")
        raise typer.Exit(1)  # noqa: B904
    except ValidationError as exc:
        err_console.print(f"Validation errors in {config!r}:")
        for error in exc.errors():
            err_console.print(f"  {' → '.join(str(x) for x in error['loc'])}: {error['msg']}")
        raise typer.Exit(1)  # noqa: B904


# ─── Keys subcommands ──────────────────────────────────────────────────────────

keys_app = typer.Typer(help="Key management.")
app.add_typer(keys_app, name="keys")


@keys_app.command("generate")
def keys_generate(
    output: str = typer.Option("keys/umbra.key", "--output", "-o", help="Output path."),
) -> None:
    """Generate a new Umbra key pair and save the private key."""
    import base64

    from umbra.core.crypto import KeyPair

    kp = KeyPair.generate_and_save(output)
    console.print(f"[green]Private key saved to {output!r}[/green]")
    console.print(f"Public key (base64): base64:{base64.b64encode(kp.public).decode()}")
    console.print(f"Fingerprint: {kp.fingerprint}")


@keys_app.command("show")
def keys_show(
    key_file: str = typer.Argument("keys/umbra.key"),
) -> None:
    """Show the public key and fingerprint for a private key file."""
    import base64

    from umbra.core.crypto import KeyPair

    try:
        kp = KeyPair.load(key_file)
    except FileNotFoundError:
        err_console.print(f"Key file not found: {key_file!r}")
        raise typer.Exit(1)  # noqa: B904

    console.print(f"Public key: base64:{base64.b64encode(kp.public).decode()}")
    console.print(f"Fingerprint: {kp.fingerprint}")


# ─── Transports subcommands ────────────────────────────────────────────────────


@app.command("transports")
def list_transports() -> None:
    """List all installed transport plugins."""
    from umbra.core.registry import get_registry

    reg = get_registry()
    available = reg.available()

    if not available:
        console.print("[yellow]No transports installed.[/yellow]")
        console.print("Install packages like umbra-transport-raw to add transports.")
        return

    table = Table(title="Installed Transports")
    table.add_column("Name", style="cyan")
    for name in available:
        table.add_row(name)
    console.print(table)


# ─── Bridge line ──────────────────────────────────────────────────────────────


@app.command("bridge-line")
def bridge_line(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    transport: str = typer.Option("raw-tcp", "--transport", "-t", help="Transport name."),
) -> None:
    """Print a Tor PT bridge line for use in torrc / Tor Browser."""
    import base64

    from umbra.common.config import load_config_or_default
    from umbra.core.crypto import KeyPair

    cfg = load_config_or_default(config)
    key_file = cfg.server.key_file if hasattr(cfg.server, "key_file") else "keys/umbra.key"

    try:
        kp = KeyPair.load(key_file)
    except FileNotFoundError:
        err_console.print(f"Key file not found: {key_file!r}. Run 'umbra keys generate' first.")
        raise typer.Exit(1)  # noqa: B904

    server_addr = cfg.server.listen
    pub_b64 = base64.b64encode(kp.public).decode()
    line = f"Bridge {transport} {server_addr} server_public_key=base64:{pub_b64}"
    console.print(line)
    console.print("\n[dim]Add this line to your torrc under the [Bridge] section.[/dim]")


# ─── Version ──────────────────────────────────────────────────────────────────


@app.command()
def version() -> None:
    """Show Umbra version information."""
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as pkg_version

    packages = [
        "umbra-common",
        "umbra-core",
        "umbra-client",
        "umbra-server",
        "umbra-transport-raw",
        "umbra-cli",
    ]
    table = Table(title="Umbra Package Versions")
    table.add_column("Package", style="cyan")
    table.add_column("Version")

    for pkg in packages:
        try:
            v = pkg_version(pkg)
        except PackageNotFoundError:
            v = "[dim]not installed[/dim]"
        table.add_row(pkg, v)

    console.print(table)


# ─── Logs ─────────────────────────────────────────────────────────────────────


@app.command()
def logs(
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="Explicit API URL (overrides --role)."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
    lines: int = typer.Option(50, "--lines", "-n", help="Number of recent log lines."),
    level: str = typer.Option("info", "--level", "-l", help="Minimum log level."),
) -> None:
    """Show recent logs from the running Umbra daemon."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.get(f"{url}/api/v1/logs", params={"n": lines, "level": level}, timeout=5)
        if r.status_code == 200:
            data = r.json()
            for entry in data.get("logs", []):
                ts = entry.get("timestamp", "")
                lvl = entry.get("level", "info").upper()
                msg = entry.get("message", "")
                color = {"DEBUG": "dim", "INFO": "blue", "WARNING": "yellow", "ERROR": "red"}.get(
                    lvl, "white"
                )
                console.print(f"[dim]{ts}[/dim] [{color}]{lvl:7s}[/{color}] {msg}")
        else:
            err_console.print(f"API error: {r.status_code} {r.text}")
            raise typer.Exit(1)
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}. Is Umbra running?")
        raise typer.Exit(1)  # noqa: B904


def main() -> None:
    app()


if __name__ == "__main__":
    main()
