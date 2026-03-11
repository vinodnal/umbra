"""Umbra CLI — typer + rich command line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich import print as rprint
from rich.console import Console
from rich.table import Table
import typer

from umbra.cli.dev import _follow_log_files, dev_app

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


def _run_daemon(config_path: str, mode: str) -> None:
    """Run the daemon loop. Invoked directly or as a hupper worker entry point."""
    import anyio

    from umbra.common.config import init_config_manager

    cfg = init_config_manager(config_path).get()
    console.print(f"[green]Starting Umbra in {mode!r} mode...[/green]")

    if mode == "client":
        from umbra.client.daemon import ClientDaemon

        while True:
            d = ClientDaemon.from_config(cfg)
            anyio.run(d.run)
            if not d._should_restart:
                break
            console.print("[yellow]Restarting client daemon...[/yellow]")
    elif mode == "server":
        from umbra.server.daemon import ServerDaemon

        while True:
            d = ServerDaemon.from_config(cfg)  # type: ignore[assignment]
            anyio.run(d.run)
            if not d._should_restart:
                break
            console.print("[yellow]Restarting server daemon...[/yellow]")
    else:
        err_console.print(f"Unknown mode: {mode!r}")
        raise SystemExit(1)


@app.command()
def start(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    mode: str = typer.Option("", "--mode", "-m", help="Override mode (client/server)."),
    daemon: bool = typer.Option(False, "--daemon", "-d", help="Run in background (daemon mode)."),
    reload: bool = typer.Option(
        False, "--reload", help="Watch source files and auto-restart on changes (dev only)."
    ),
) -> None:
    """Start the Umbra tunnel (client or server based on config)."""
    from umbra.common.config import init_config_manager

    cfg = init_config_manager(config).get()
    actual_mode = mode or cfg.general.mode

    if reload:
        import hupper  # type: ignore[import-untyped]

        console.print(
            f"[green]Starting Umbra in {actual_mode!r} mode "
            f"[dim](--reload: watching for changes)[/dim][/green]"
        )
        hupper.start_reloader(
            "umbra.cli.main._run_daemon",
            worker_kwargs={"config_path": config, "mode": actual_mode},
        )
    else:
        _run_daemon(config, actual_mode)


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


# ─── Restart ───────────────────────────────────────────────────────────────────


@app.command()
def restart(
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="Explicit API URL (overrides --role)."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Signal the running Umbra daemon to stop (process manager will restart it)."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.post(f"{url}/api/v1/restart", timeout=5)
        if r.status_code == 200:
            console.print(f"[yellow]{r.json().get('message', 'Restart signal sent.')}[/yellow]")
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
    except (OSError, ValueError) as exc:  # file I/O or TOML parse error not covered above
        err_console.print(f"Error reading {config!r}: {exc}")
        raise typer.Exit(1)  # noqa: B904


@config_app.command("reload")
def config_reload(
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="Explicit API URL (overrides --role)."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Hot-reload config in the running daemon.

    Applies log level, API key, CORS origins, and allowed_keys_dir from the
    current umbra.toml without restarting the daemon. Other changes require
    a full restart.
    """
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.post(f"{url}/api/v1/config/reload", timeout=5)
        if r.status_code == 200:
            console.print(f"[green]{r.json().get('message', 'OK')}[/green]")
        else:
            err_console.print(f"Error: {r.status_code} {r.text}")
            raise typer.Exit(1)
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}.")
        raise typer.Exit(1)  # noqa: B904


@config_app.command("get")
def config_get(
    field: str = typer.Argument(
        ...,
        help="Dotted field path: 'section.key' (e.g. 'general.mode') or bare section name.",
    ),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
) -> None:
    """Print a config field value or an entire section."""
    import tomli_w

    from umbra.common.config import ConfigManager

    mgr = ConfigManager(config)
    mgr.load()

    section, _, key = field.partition(".")
    section_model = getattr(mgr.get(), section, None)
    if section_model is None:
        err_console.print(f"Unknown section: {section!r}")
        raise typer.Exit(1)

    if not key:
        section_dict = (
            section_model.model_dump(exclude_none=True)
            if hasattr(section_model, "model_dump")
            else {k: v for k, v in dict(section_model).items() if v is not None}
        )
        console.print(tomli_w.dumps({section: section_dict}).strip())
        return

    section_dict = (
        section_model.model_dump() if hasattr(section_model, "model_dump") else dict(section_model)
    )
    key_parts = key.split(".")
    value: Any = section_dict
    for part in key_parts:
        if not isinstance(value, dict) or part not in value:
            err_console.print(f"Unknown field {key!r} in section {section!r}.")
            raise typer.Exit(1)
        value = value[part]
    console.print(repr(value))


@config_app.command("set")
def config_set(
    field: str = typer.Argument(
        ..., help="Dotted field path in 'section.key' format (e.g. 'general.mode')."
    ),
    value: str = typer.Argument(..., help="New value (JSON-typed: strings, numbers, booleans)."),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
) -> None:
    """Set a config field value and save to the config file."""
    import json

    from umbra.common.config import ConfigManager
    from umbra.common.errors import ConfigError

    section, _, key = field.partition(".")
    if not section or not key:
        err_console.print(
            f"Field must be 'section.key' format (e.g. 'general.mode'), got: {field!r}"
        )
        raise typer.Exit(1)

    try:
        coerced: Any = json.loads(value)
    except json.JSONDecodeError:
        coerced = value  # treat as plain string

    mgr = ConfigManager(config)
    try:
        mgr.load()
        parts = key.split(".")
        updates: dict[str, Any] = {}
        node = updates
        for part in parts[:-1]:
            node[part] = {}
            node = node[part]
        node[parts[-1]] = coerced
        mgr.update(section, updates)
        console.print(f"[green]Set {field!r} = {coerced!r} in {config!r}[/green]")
    except ConfigError as exc:
        err_console.print(f"Config error: {exc}")
        raise typer.Exit(1)  # noqa: B904
    except (OSError, ValueError) as exc:  # file I/O or serialisation error not covered above
        err_console.print(f"Error: {exc}")
        raise typer.Exit(1)  # noqa: B904


@config_app.command("env")
def config_env(
    section: str = typer.Argument("", help="Section to filter (omit for all sections)."),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
) -> None:
    """Print the environment variable name for each config field.

    Uses the UMBRA_<SECTION>__<KEY> format (double underscore).

    Examples::

      UMBRA_GENERAL__MODE=bridge
      UMBRA_GENERAL__LOG__LEVEL=debug
      UMBRA_SERVER__MAX_SESSIONS=500
      UMBRA_API__API_KEY=my-secret
    """
    from umbra.common.config import (
        load_config_or_default,
    )

    cfg = load_config_or_default(config)
    _SECTION_MODELS: dict[str, Any] = {
        "general": cfg.general,
        "client": cfg.client,
        "server": cfg.server,
        "api": cfg.api,
        "metrics": cfg.metrics,
    }

    sections_to_show = [section] if section else list(_SECTION_MODELS.keys())
    for s in sections_to_show:
        if s not in _SECTION_MODELS:
            err_console.print(
                f"Unknown section: {s!r}. Valid sections: {', '.join(_SECTION_MODELS)}"
            )
            raise typer.Exit(1)

    _SENSITIVE = frozenset({"password", "api_key", "token", "secret", "cookie"})

    def _flatten_fields(
        d: dict[str, Any],
        prefix: str = "",
    ) -> list[tuple[str, Any]]:
        """Flatten a nested dict to a list of (dotted_key, value) tuples."""
        result: list[tuple[str, Any]] = []
        for k, v in d.items():
            full_key = f"{prefix}{k}" if prefix else k
            if isinstance(v, dict):
                result.extend(_flatten_fields(v, f"{full_key}."))
            else:
                result.append((full_key, v))
        return result

    table = Table(title="Config → Env Var Mapping  (UMBRA_<SECTION>__<KEY>)")
    table.add_column("Section", style="cyan")
    table.add_column("Field", style="magenta")
    table.add_column("Env Var", style="green")
    table.add_column("Current Value")

    for sec in sections_to_show:
        sec_instance = _SECTION_MODELS[sec]
        sec_dict: dict[str, Any] = (
            sec_instance.model_dump() if hasattr(sec_instance, "model_dump") else {}
        )
        for field_path, value in _flatten_fields(sec_dict):
            env_key = field_path.upper().replace(".", "__")
            env_var = f"UMBRA_{sec.upper()}__{env_key}"
            is_sensitive = any(tok in field_path.lower() for tok in _SENSITIVE)
            if is_sensitive and value:
                val_str = "***"
            elif value is not None:
                val_str = str(value)
            else:
                val_str = "—"
            table.add_row(sec, field_path, env_var, val_str)

    console.print(table)
    console.print()
    console.print(
        "[dim]Format:  [green]UMBRA_<SECTION>__<KEY>=<value>[/green]  "
        "(double underscore separator)[/dim]"
    )
    console.print("[dim]Nested:  [green]UMBRA_GENERAL__LOG__LEVEL=debug[/green][/dim]")
    console.print(
        "[dim]Note:    Hyphens in transport names are not supported in env var names.[/dim]"
    )
    console.print("[dim]         Use the config file for transport-specific settings.[/dim]")


@config_app.command("edit")
def config_edit(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
) -> None:
    """Open the config file in $EDITOR, then validate on save."""
    import os
    from pathlib import Path
    import subprocess

    from pydantic import ValidationError

    from umbra.common.config import UmbraConfig

    path = Path(config)
    if not path.exists():
        err_console.print(
            f"Config file not found: {config!r}. Run 'umbra config init' to create one."
        )
        raise typer.Exit(1)

    editor = os.environ.get(
        "EDITOR", os.environ.get("VISUAL", "notepad" if os.name == "nt" else "vi")
    )
    result = subprocess.run([editor, str(path.resolve())], check=False)  # noqa: S603
    if result.returncode != 0:
        err_console.print(
            f"[yellow]Editor exited with code {result.returncode}. "
            "File may not have been saved.[/yellow]"
        )

    try:
        UmbraConfig.from_toml(config)
        console.print(f"[green]✓ Config {config!r} is valid[/green]")
    except ValidationError as exc:
        err_console.print("[yellow]Warning: Config has validation errors after edit:[/yellow]")
        for error in exc.errors():
            err_console.print(f"  {' → '.join(str(x) for x in error['loc'])}: {error['msg']}")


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

transports_app = typer.Typer(help="Transport plugin management.")
app.add_typer(transports_app, name="transports")


@transports_app.callback(invoke_without_command=True)
def transports_root(ctx: typer.Context) -> None:
    """List or manage transport plugins. Run without subcommand to list all."""
    if ctx.invoked_subcommand is None:
        _list_transports_table()


def _list_transports_table(config_file: str = "umbra.toml") -> None:
    """Print the transport list table."""
    from umbra.common.config import load_config_or_default
    from umbra.core.registry import get_registry

    reg = get_registry()
    cfg = load_config_or_default(config_file)
    available = reg.available()

    if not available:
        console.print("[yellow]No transports installed.[/yellow]")
        console.print("Install packages like umbra-transport-raw to add transports.")
        return

    table = Table(title="Installed Transports")
    table.add_column("Name", style="cyan")
    table.add_column("Enabled", justify="center")
    for name in available:
        tcfg = cfg.get_transport_config(name)
        enabled_str = "[green]✓[/green]" if tcfg.enabled else "[dim]-[/dim]"
        table.add_row(name, enabled_str)
    console.print(table)


@transports_app.command("show")
def transports_show(
    name: str = typer.Argument(..., help="Transport name to inspect (e.g. raw-tcp)."),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    api_url: str = typer.Option("", "--api", help="API URL (uses local config if empty)."),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Show detailed info about a transport: config values and field schema."""
    if api_url or role:
        import httpx

        url = _resolve_api_url(api_url or _DEFAULT_SERVER_API, role)
        try:
            r = httpx.get(f"{url}/api/v1/transports/{name}", timeout=5)
            if r.status_code == 404:
                err_console.print(f"Transport '{name}' not found.")
                raise typer.Exit(1)
            r.raise_for_status()
            detail = r.json()

            r_schema = httpx.get(f"{url}/api/v1/transports/{name}/schema", timeout=5)
            schema: dict[str, Any] = r_schema.json() if r_schema.status_code == 200 else {}
        except httpx.ConnectError:
            err_console.print(f"Cannot connect to API at {url}.")
            raise typer.Exit(1)  # noqa: B904

        rprint(f"[bold cyan]Transport:[/bold cyan] {detail['name']}")
        rprint(
            f"[bold]Status:[/bold]   {detail.get('status', '—')}  "
            f"| Enabled: {'[green]✓[/green]' if detail.get('enabled') else '[dim]-[/dim]'}"
        )
        rprint(
            f"[bold]Sent:[/bold]     {_fmt_bytes(detail.get('bytes_sent', 0))}"
            f"  Received: {_fmt_bytes(detail.get('bytes_received', 0))}"
            f"  Latency: {_fmt_latency(detail.get('latency_ms'))}"
        )
        _print_transport_schema_table(name, detail.get("config", {}), schema)
    else:
        # File-based: read config directly
        from umbra.common.config import get_transport_config_class, load_config_or_default
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            err_console.print(
                f"Transport '{name}' is not installed. "
                "Install its package or check the transport name."
            )
            raise typer.Exit(1)

        cfg = load_config_or_default(config)
        tcfg = cfg.get_transport_config(name)
        rprint(f"[bold cyan]Transport:[/bold cyan] {name}")
        rprint(f"[bold]Enabled:[/bold]   {'[green]✓[/green]' if tcfg.enabled else '[dim]-[/dim]'}")
        rprint(f"[bold]Config file:[/bold] {config}")

        config_dict = tcfg.model_dump()
        config_cls = get_transport_config_class(name)
        raw_schema = config_cls.model_json_schema()
        _print_transport_schema_table(name, config_dict, raw_schema)


def _print_transport_schema_table(
    transport_name: str,
    config_dict: dict[str, Any],
    schema: dict[str, Any],
) -> None:
    """Render a Rich table showing config keys, values, types, and descriptions."""
    properties: dict[str, Any] = schema.get("properties", schema.get("fields", {}))

    table = Table(title=f"Config: {transport_name}")
    table.add_column("Field", style="cyan", no_wrap=True)
    table.add_column("Value")
    table.add_column("Type", style="dim")
    table.add_column("Description", style="dim")

    all_keys = list(properties.keys()) or list(config_dict.keys())
    _SENSITIVE = frozenset({"password", "api_key", "token", "secret", "cookie"})

    for key in all_keys:
        field_def: dict[str, Any] = properties.get(key, {})
        val = config_dict.get(key, "—")

        # Mask sensitive fields
        if any(tok in key.lower() for tok in _SENSITIVE) and val and val != "—":
            val_str = "***"
        elif isinstance(val, list):
            val_str = ", ".join(str(v) for v in val)
        else:
            val_str = str(val) if val is not None else "—"

        # Extract type from anyOf (nullable) or plain type
        ftype = field_def.get("type", "")
        if not ftype and "anyOf" in field_def:
            non_null = [x.get("type", "") for x in field_def["anyOf"] if x.get("type") != "null"]
            ftype = non_null[0] if non_null else ""

        desc = str(field_def.get("description", ""))
        table.add_row(key, val_str, ftype, desc)

    console.print(table)


@transports_app.command("list")
def transports_list(
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
) -> None:
    """List all installed transport plugins with enabled state."""
    _list_transports_table(config)


@transports_app.command("enable")
def transports_enable(
    name: str = typer.Argument(..., help="Transport name to enable (e.g. raw-tcp)."),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    api_url: str = typer.Option("", "--api", help="API URL (uses file edit if empty)."),
) -> None:
    """Enable a transport (updates umbra.toml or via API)."""
    if api_url:
        import httpx

        try:
            r = httpx.post(f"{api_url}/api/v1/transports/{name}/enable", timeout=5)
            if r.status_code == 200:
                console.print(f"[green]{r.json().get('message', 'OK')}[/green]")
            else:
                err_console.print(f"API error: {r.status_code} {r.text}")
                raise typer.Exit(1)
        except httpx.ConnectError:
            err_console.print(f"Cannot connect to API at {api_url}.")
            raise typer.Exit(1)  # noqa: B904
    else:
        _set_transport_enabled(name, True, config)
        console.print(f"[green]Transport '{name}' enabled in {config!r}.[/green]")
        console.print("[dim]Restart the daemon to apply changes.[/dim]")


@transports_app.command("disable")
def transports_disable(
    name: str = typer.Argument(..., help="Transport name to disable."),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    api_url: str = typer.Option("", "--api", help="API URL (uses file edit if empty)."),
) -> None:
    """Disable a transport (updates umbra.toml or via API)."""
    if api_url:
        import httpx

        try:
            r = httpx.post(f"{api_url}/api/v1/transports/{name}/disable", timeout=5)
            if r.status_code == 200:
                console.print(f"[yellow]{r.json().get('message', 'OK')}[/yellow]")
            else:
                err_console.print(f"API error: {r.status_code} {r.text}")
                raise typer.Exit(1)
        except httpx.ConnectError:
            err_console.print(f"Cannot connect to API at {api_url}.")
            raise typer.Exit(1)  # noqa: B904
    else:
        _set_transport_enabled(name, False, config)
        console.print(f"[yellow]Transport '{name}' disabled in {config!r}.[/yellow]")
        console.print("[dim]Restart the daemon to apply changes.[/dim]")


@transports_app.command("restart")
def transports_restart(
    name: str = typer.Argument(..., help="Transport name to restart."),
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="API URL of the running daemon."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Restart a transport in the running daemon via the API."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        r = httpx.post(f"{url}/api/v1/transports/{name}/restart", timeout=5)
        if r.status_code == 200:
            console.print(f"[green]{r.json().get('message', 'Restart scheduled.')}[/green]")
        elif r.status_code == 404:
            err_console.print(f"Transport '{name}' not found. Is it installed?")
            raise typer.Exit(1)
        else:
            err_console.print(f"API error: {r.status_code} {r.text}")
            raise typer.Exit(1)
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}. Is Umbra running?")
        raise typer.Exit(1)  # noqa: B904


@transports_app.command("stats")
def transports_stats(
    name: str = typer.Argument("", help="Transport name (omit for all)."),
    api_url: str = typer.Option(
        _DEFAULT_SERVER_API, "--api", help="API URL of the running daemon."
    ),
    role: str = typer.Option(
        "", "--role", "-r", help="Daemon role: 'server' (default :8081) or 'client' (:8082)."
    ),
) -> None:
    """Show live stats for one or all transports."""
    import httpx

    url = _resolve_api_url(api_url, role)
    try:
        if name:
            r = httpx.get(f"{url}/api/v1/transports/{name}", timeout=5)
            if r.status_code == 404:
                err_console.print(f"Transport '{name}' not found.")
                raise typer.Exit(1)
            r.raise_for_status()
            d = r.json()
            table = Table(title=f"Transport: {d['name']}")
            table.add_column("Field", style="cyan")
            table.add_column("Value")
            table.add_row("Status", str(d.get("status", "—")))
            table.add_row("Enabled", "✓" if d.get("enabled") else "-")
            table.add_row("Sent", _fmt_bytes(d.get("bytes_sent", 0)))
            table.add_row("Received", _fmt_bytes(d.get("bytes_received", 0)))
            table.add_row("Latency", _fmt_latency(d.get("latency_ms")))
            console.print(table)
        else:
            r = httpx.get(f"{url}/api/v1/status", timeout=5)
            r.raise_for_status()
            data = r.json()
            transports = data.get("transports", [])
            if not transports:
                console.print("[dim]No active transports.[/dim]")
                return
            table = Table(title="Active Transport Stats")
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
    except httpx.ConnectError:
        err_console.print(f"Cannot connect to API at {url}. Is Umbra running?")
        raise typer.Exit(1)  # noqa: B904


@transports_app.command("configure")
def transports_configure(
    name: str = typer.Argument(..., help="Transport name to configure."),
    settings: list[str] = typer.Argument(  # noqa: B008
        ..., help="Key=value pairs to set (e.g. address=relay.example.com:443 enabled=true)."
    ),
    config: str = typer.Option("umbra.toml", "--config", "-c", help="Config file path."),
    api_url: str = typer.Option("", "--api", help="API URL (uses file edit if empty)."),
) -> None:
    """Configure a transport by setting key=value pairs.

    Example:
        umbra transports configure raw-tcp address=relay.example.com:443
        umbra transports configure raw-tls sni=cdn.example.com verify=true
    """
    updates: dict[str, Any] = {}
    for kv in settings:
        if "=" not in kv:
            err_console.print(f"Invalid setting {kv!r}: must be key=value")
            raise typer.Exit(1)
        k, _, v = kv.partition("=")
        # Coerce booleans and integers
        if v.lower() == "true":
            updates[k] = True
        elif v.lower() == "false":
            updates[k] = False
        else:
            try:
                updates[k] = int(v)
            except ValueError:
                try:
                    updates[k] = float(v)
                except ValueError:
                    updates[k] = v

    if api_url:
        import httpx

        try:
            r = httpx.put(
                f"{api_url}/api/v1/transports/{name}/config",
                json={"config": updates},
                timeout=5,
            )
            if r.status_code == 200:
                console.print(f"[green]{r.json().get('message', 'Config updated.')}[/green]")
            elif r.status_code == 404:
                err_console.print(f"Transport '{name}' not found.")
                raise typer.Exit(1)
            else:
                err_console.print(f"API error: {r.status_code} {r.text}")
                raise typer.Exit(1)
        except httpx.ConnectError:
            err_console.print(f"Cannot connect to API at {api_url}.")
            raise typer.Exit(1)  # noqa: B904
    else:
        _modify_transport_file(name, updates, config)
        console.print(f"[green]Transport '{name}' config updated in {config!r}.[/green]")
        for k, v in updates.items():
            console.print(f"  {k} = {v!r}")
        console.print("[dim]Restart the daemon to apply changes.[/dim]")


def _set_transport_enabled(name: str, enabled: bool, config_file: str = "umbra.toml") -> None:
    """Toggle transport enabled flag directly in a TOML file."""
    _modify_transport_file(name, {"enabled": enabled}, config_file)


def _modify_transport_file(
    name: str, updates: dict[str, Any], config_file: str = "umbra.toml"
) -> None:
    """Apply *updates* to [transport.<name>] section in a TOML file.

    Delegates to the shared ``update_transport_in_toml`` utility from umbra-common.
    """
    from umbra.common.config import update_transport_in_toml

    update_transport_in_toml(config_file, name, updates)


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
    config: str = typer.Option(
        "umbra.toml",
        "--config",
        "-c",
        help=(
            "Config file to read the log file path from. "
            "Defaults to umbra.toml. "
            "For the dev stack use config/dev-server.toml or config/dev-client.toml."
        ),
    ),
    role: str = typer.Option(
        "server",
        "--role",
        "-r",
        help="Daemon role: 'server' (default → :8081) or 'client' (→ :8082). Affects API URL.",
    ),
    file_path: str = typer.Option(
        "",
        "--file",
        help="Explicit log file path. Overrides general.log.file in the config.",
    ),
    follow: bool = typer.Option(
        False,
        "--follow",
        "-f",
        help="Follow log output continuously (Ctrl+C to stop).",
    ),
    lines: int = typer.Option(50, "--lines", "-n", help="Historical lines to show."),
    source: str = typer.Option(
        "auto",
        "--source",
        help=(
            "Log source: auto | file | api. "
            "'auto' uses the log file when --follow is set, the API otherwise."
        ),
    ),
    api_url: str = typer.Option(
        "",
        "--api",
        help="API URL override (source=api only). Defaults to the role-based address.",
    ),
    level: str = typer.Option(
        "info",
        "--level",
        "-l",
        help="Minimum log level filter (source=api only).",
    ),
) -> None:
    """Show or follow logs from a running Umbra daemon.

    By default a snapshot of recent log entries is fetched from the
    daemon's REST API.  Pass ``--follow`` to tail the configured log file
    continuously instead.  The log file path is read from
    ``general.log.file`` in the config; use ``--file PATH`` to override.

    The log source can be forced with ``--source api | file | auto``.

    Examples::

      umbra logs                                   # API snapshot, server role
      umbra logs --role client                     # client API snapshot
      umbra logs --follow                          # follow server log file
      umbra logs --follow --role client            # follow client log file
      umbra logs --follow --config config/dev-server.toml
      umbra logs --file logs/custom.log --follow   # explicit file path
    """
    from pathlib import Path as _Path

    eff_source = source.lower()
    if eff_source == "auto":
        eff_source = "file" if (follow or file_path) else "api"

    # ── File source (follow or explicit path) ─────────────────────────────────
    if eff_source == "file":
        resolved: str | None = file_path or None

        if not resolved:
            cfg_path = config
            # Fall back to a role-specific dev config when umbra.toml is absent.
            if not _Path(cfg_path).exists() and role in ("server", "client"):
                dev_cfg = f"config/dev-{role}.toml"
                if _Path(dev_cfg).exists():
                    cfg_path = dev_cfg
                    console.print(f"[dim]Config {config!r} not found — using {cfg_path!r}[/dim]")

            try:
                from umbra.common.config import UmbraConfig
                from umbra.common.errors import ConfigError

                cfg = UmbraConfig.from_toml(cfg_path)
                resolved = cfg.general.log.file
            except (ConfigError, OSError, ValueError) as exc:
                err_console.print(f"Cannot load config {cfg_path!r}: {exc}")
                raise typer.Exit(1)  # noqa: B904

        if not resolved:
            err_console.print(
                "No log file configured.\n"
                'Set [bold]file = "logs/daemon.log"[/bold] under [general.log] '
                "in your config and restart the daemon."
            )
            raise typer.Exit(1)

        log_file = _Path(resolved)
        if not log_file.is_absolute():
            log_file = _Path.cwd() / log_file

        if not log_file.exists():
            err_console.print(
                f"Log file not found: {log_file}\n"
                "The daemon may not be running yet, or it hasn't produced any output."
            )
            raise typer.Exit(1)

        label = role if role else "daemon"
        console.print(f"[dim]source: {log_file}[/dim]")
        _follow_log_files([(label, log_file)], lines=lines, follow=follow)
        return

    # ── API source (snapshot) ─────────────────────────────────────────────────
    import httpx

    eff_api_url = api_url or (_DEFAULT_CLIENT_API if role == "client" else _DEFAULT_SERVER_API)
    try:
        r = httpx.get(
            f"{eff_api_url}/api/v1/logs",
            params={"n": lines, "level": level},
            timeout=5,
        )
        if r.status_code == 200:
            data = r.json()
            for entry in data.get("logs", []):
                ts = entry.get("timestamp", "")
                lvl = entry.get("level", "info").upper()
                msg = entry.get("message", "")
                color = {
                    "DEBUG": "dim",
                    "INFO": "blue",
                    "WARNING": "yellow",
                    "ERROR": "red",
                }.get(lvl, "white")
                console.print(f"[dim]{ts}[/dim] [{color}]{lvl:7s}[/{color}] {msg}")
        else:
            err_console.print(f"API error: {r.status_code} {r.text}")
            raise typer.Exit(1)
    except httpx.ConnectError:
        err_console.print(
            f"Cannot connect to API at {eff_api_url}.\n"
            "Is Umbra running?  For file-based logs use: [cyan]umbra logs --follow[/cyan]"
        )
        raise typer.Exit(1)  # noqa: B904


def main() -> None:
    app()


if __name__ == "__main__":
    main()
