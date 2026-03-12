"""All ``umbra dev`` subcommands (up, down, ps, logs, restart, test, lint, …)."""

from __future__ import annotations

from collections.abc import Callable  # noqa: TC003
import contextlib
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Annotated

from rich.console import Console
from rich.table import Table
import typer

from ._const import (
    COMPONENTS,
    DEV_LOG_DIR,
    LOG_COLORS,
    PM2_CONFIG_FILE,
)
from ._errors import DevError
from ._logs import follow_log_files, resolve_log_file
from ._pm2 import (
    find_pm2,
    pm2_list,
    pm2_pid,
    pm2_restart,
    pm2_start,
    pm2_status_str,
    pm2_stop,
    require_pm2,
    write_pm2_config,
)
from ._proc import port_in_use, wait_for_port
from ._setup import find_root

console = Console()
err_console = Console(stderr=True, style="bold red")


# ── up ────────────────────────────────────────────────────────────────────────


def register_up(app: typer.Typer) -> None:
    @app.command("up")
    def dev_up(
        watch: Annotated[
            bool,
            typer.Option("--watch", "-w", help="Enable auto-reload for server/client."),
        ] = False,
        only: Annotated[
            str | None,
            typer.Option(
                "--only",
                help="Start only specific components (comma-separated: server,client,web).",
            ),
        ] = None,
    ) -> None:
        """Start the dev stack (server + client + web) managed by PM2."""
        require_pm2()
        root = find_root()

        names = [n.strip() for n in only.split(",")] if only else list(COMPONENTS.keys())
        invalid = set(names) - set(COMPONENTS.keys())
        if invalid:
            err_console.print(
                f"[red]unknown component(s): {', '.join(sorted(invalid))}.[/red] "
                f"Valid: {', '.join(COMPONENTS.keys())}"
            )
            raise typer.Exit(1)

        # ── Port-conflict check ───────────────────────────────────────────
        blocked: list[tuple[str, int]] = []
        for name in names:
            cfg = COMPONENTS[name]
            for port in (cfg.get("port"), cfg.get("api_port")):
                if port and port_in_use(port):
                    blocked.append((name, port))

        if blocked:
            err_console.print("[bold red]Port conflict — cannot start dev stack:[/bold red]")
            for name, port in blocked:
                color = LOG_COLORS.get(name, "white")
                err_console.print(
                    f"  [{color}]{name}[/] port [cyan]{port}[/cyan] is already in use"
                )
            err_console.print(
                "\nRun [cyan]umbra dev ps[/cyan] to inspect running components, "
                "or [cyan]umbra dev down[/cyan] to stop them."
            )
            raise typer.Exit(1)

        # ── Write PM2 config and start ────────────────────────────────────
        console.print(f"[bold]Starting dev stack[/bold] (PM2 — {', '.join(names)}) …")
        write_pm2_config(root, watch=watch)
        pm2_start(root, names=names)

        # ── Wait for ports ────────────────────────────────────────────────
        for name in names:
            cfg = COMPONENTS[name]
            # Use ready_port (falls back to port) — client API starts
            # immediately; SOCKS5 only binds after the tunnel is established.
            port = cfg.get("ready_port") or cfg.get("port")
            # Next.js needs more time to compile; Python daemons start fast.
            timeout = 60.0 if name == "web" else 30.0
            if port:
                color = LOG_COLORS.get(name, "white")
                ok = wait_for_port(port, timeout=timeout)
                symbol = "[green]✓[/green]" if ok else "[yellow]⚠[/yellow]"
                console.print(
                    f"  {symbol} [{color}]{name}[/][dim]:{port}[/dim] "
                    + ("ready" if ok else "timeout — check logs")
                )

        # ── Summary table ─────────────────────────────────────────────────
        console.print()
        _print_ps_table(root, names)
        console.print()
        console.print("  Logs:  [cyan]umbra dev logs[/cyan]")
        console.print("  Stop:  [cyan]umbra dev down[/cyan]")


# ── down ──────────────────────────────────────────────────────────────────────


def register_down(app: typer.Typer) -> None:
    @app.command("down")
    def dev_down(
        only: Annotated[
            str | None,
            typer.Option(
                "--only",
                help="Stop only specific components (comma-separated: server,client,web).",
            ),
        ] = None,
    ) -> None:
        """Stop the dev stack by removing apps from PM2."""
        require_pm2()
        root = find_root()

        names = [n.strip() for n in only.split(",")] if only else list(COMPONENTS.keys())
        invalid = set(names) - set(COMPONENTS.keys())
        if invalid:
            err_console.print(f"[red]unknown component(s): {', '.join(sorted(invalid))}.[/red]")
            raise typer.Exit(1)

        console.print(f"[bold]Stopping[/bold] {', '.join(names)} …")
        pm2_stop(root, names=names)

        # ── Wait for port release ─────────────────────────────────────────
        for name in names:
            cfg = COMPONENTS[name]
            port = cfg.get("port")
            if port and port_in_use(port):
                # Give PM2 a moment; don't block too long
                import time

                for _ in range(10):
                    time.sleep(0.5)
                    if not port_in_use(port):
                        break

        console.print("[green]Dev stack stopped.[/green]")


# ── ps ────────────────────────────────────────────────────────────────────────


def _print_ps_table(root: Path, names: list[str] | None = None) -> None:
    """Print a Rich table of PM2 process status."""
    procs = pm2_list(root)
    table = Table(title="Umbra Dev Stack", show_header=True, header_style="bold cyan")
    table.add_column("Component", style="bold")
    table.add_column("PID", justify="right")
    table.add_column("Status")
    table.add_column("Restarts", justify="right")
    table.add_column("Port(s)")
    table.add_column("Log")

    filter_names = names if names else list(COMPONENTS.keys())
    for comp_name in filter_names:
        cfg = COMPONENTS[comp_name]
        color = LOG_COLORS.get(comp_name, "white")
        proc = next((p for p in procs if p.get("name") == f"umbra-{comp_name}"), None)
        if proc is None:
            table.add_row(
                f"[{color}]{comp_name}[/{color}]",
                "—",
                "[dim]not running[/dim]",
                "—",
                _fmt_ports(cfg),
                "—",
            )
            continue
        pid = pm2_pid(proc)
        pid_str = str(pid) if pid else "—"
        status_str = pm2_status_str(proc)
        restarts = str(proc.get("pm2_env", {}).get("restart_time", 0))
        log_file = str(Path(DEV_LOG_DIR) / f"{comp_name}.log")
        table.add_row(
            f"[{color}]{comp_name}[/{color}]",
            pid_str,
            status_str,
            restarts,
            _fmt_ports(cfg),
            f"[dim]{log_file}[/dim]",
        )
    console.print(table)


def _fmt_ports(cfg: dict[str, object]) -> str:
    parts: list[str] = []
    if p := cfg.get("port"):
        parts.append(str(p))
    if p := cfg.get("api_port"):
        parts.append(f"api:{p}")
    return ", ".join(parts) if parts else "—"


def register_ps(app: typer.Typer) -> None:
    @app.command("ps")
    def dev_ps() -> None:
        """Show status of all dev stack components."""
        require_pm2()
        root = find_root()
        _print_ps_table(root)


# ── logs ──────────────────────────────────────────────────────────────────────


def register_logs(app: typer.Typer) -> None:
    @app.command("logs")
    def dev_logs(
        component: Annotated[
            str | None,
            typer.Argument(help="Component to tail (server, client, web).  Default: all."),
        ] = None,
        lines: Annotated[
            int,
            typer.Option("--lines", "-n", help="Number of historical lines to display."),
        ] = 50,
        follow: Annotated[
            bool,
            typer.Option("--follow/--no-follow", "-f/-F", help="Follow / don't follow the log."),
        ] = True,
        no_prefix: Annotated[
            bool,
            typer.Option("--no-prefix", help="Omit the [component] prefix in output."),
        ] = False,
    ) -> None:
        """Tail log files for dev stack components."""
        root = find_root()

        if component and component not in COMPONENTS:
            err_console.print(
                f"[red]unknown component '{component}'.[/red] Valid: {', '.join(COMPONENTS.keys())}"
            )
            raise typer.Exit(1)

        target_names = [component] if component else list(COMPONENTS.keys())
        targets: list[tuple[str, Path]] = []
        for name in target_names:
            log_path = resolve_log_file(root, name)
            if log_path is not None:
                targets.append((name, log_path))

        if not targets:
            err_console.print("[red]No log files found.[/red]")
            raise typer.Exit(1)

        with contextlib.suppress(KeyboardInterrupt):
            follow_log_files(targets, lines=lines, follow=follow, no_prefix=no_prefix)


# ── restart ───────────────────────────────────────────────────────────────────


def register_restart(app: typer.Typer) -> None:
    @app.command("restart")
    def dev_restart(
        component: Annotated[
            str | None,
            typer.Argument(help="Component to restart (server, client, web).  Default: all."),
        ] = None,
    ) -> None:
        """Restart one or all dev stack components via PM2."""
        require_pm2()
        root = find_root()

        if component and component not in COMPONENTS:
            err_console.print(
                f"[red]unknown component '{component}'.[/red] Valid: {', '.join(COMPONENTS.keys())}"
            )
            raise typer.Exit(1)

        names = [component] if component else None
        pm2_restart(root, names=names)
        console.print("[green]Restarted.[/green]  Run [cyan]umbra dev ps[/cyan] to check status.")


# ── test ──────────────────────────────────────────────────────────────────────


def register_test(app: typer.Typer) -> None:
    @app.command("test")
    def dev_test(
        unit: Annotated[
            bool, typer.Option("--unit", help="Run unit tests only (fast, no network).")
        ] = False,
        integration: Annotated[
            bool, typer.Option("--integration", help="Run integration tests only.")
        ] = False,
        smoke: Annotated[bool, typer.Option("--smoke", help="Run smoke tests only.")] = False,
        args: Annotated[
            list[str],
            typer.Argument(help="Extra arguments forwarded to pytest."),
        ] = [],  # noqa: B006
    ) -> None:
        """Run the test suite (or a subset)."""
        root = find_root()
        _uv = shutil.which("uv") or sys.executable

        cmd = [_uv, "run", "pytest", "--tb=short", "-q"]
        if unit:
            cmd.append("tests/unit/")
        elif integration:
            cmd.append("tests/integration/")
        elif smoke:
            cmd.append("tests/smoke/")
        else:
            cmd.append("tests/")
        cmd.extend(args)

        result = subprocess.run(cmd, cwd=root)  # noqa: S603
        if result.returncode != 0:
            raise typer.Exit(result.returncode)


# ── lint ──────────────────────────────────────────────────────────────────────


def register_lint(app: typer.Typer) -> None:
    @app.command("lint")
    def dev_lint(
        fix: Annotated[bool, typer.Option("--fix", help="Auto-fix lint issues.")] = False,
    ) -> None:
        """Run ruff lint and formatter."""
        root = find_root()
        _uv = shutil.which("uv") or sys.executable

        check_cmd = [_uv, "run", "ruff", "check", "."]
        if fix:
            check_cmd.append("--fix")
        fmt_cmd = [_uv, "run", "ruff", "format", "."]
        if not fix:
            fmt_cmd.append("--check")

        rc1 = subprocess.run(check_cmd, cwd=root).returncode  # noqa: S603
        rc2 = subprocess.run(fmt_cmd, cwd=root).returncode  # noqa: S603
        if rc1 or rc2:
            raise typer.Exit(1)


# ── typecheck ─────────────────────────────────────────────────────────────────


def register_typecheck(app: typer.Typer) -> None:
    @app.command("typecheck")
    def dev_typecheck() -> None:
        """Run mypy (Python) and tsc (TypeScript) type-checks."""
        root = find_root()
        _uv = shutil.which("uv") or sys.executable
        _pnpm = shutil.which("pnpm") or "pnpm"

        py_cmd = [_uv, "run", "mypy", "--strict", "packages/"]
        ts_cmd = [_pnpm, "--filter", "umbra-web", "run", "type-check"]

        rc1 = subprocess.run(py_cmd, cwd=root).returncode  # noqa: S603
        rc2 = subprocess.run(ts_cmd, cwd=root).returncode  # noqa: S603
        if rc1 or rc2:
            raise typer.Exit(1)


# ── build ─────────────────────────────────────────────────────────────────────


def register_build(app: typer.Typer) -> None:
    @app.command("build")
    def dev_build(
        python: Annotated[
            bool, typer.Option("--python", help="Build Python packages only.")
        ] = False,
        web: Annotated[bool, typer.Option("--web", help="Build Next.js web app only.")] = False,
    ) -> None:
        """Build Python distribution packages and/or the Next.js web app."""
        root = find_root()
        _uv = shutil.which("uv") or sys.executable
        _pnpm = shutil.which("pnpm") or "pnpm"

        do_python = python or (not python and not web)
        do_web = web or (not python and not web)

        exit_codes: list[int] = []
        if do_python:
            console.print("[bold]Building Python packages …[/bold]")
            cmd = [_uv, "build", "--all"]
            exit_codes.append(subprocess.run(cmd, cwd=root).returncode)  # noqa: S603

        if do_web:
            console.print("[bold]Building web dashboard …[/bold]")
            cmd = [_pnpm, "--filter", "umbra-web", "run", "build"]
            exit_codes.append(subprocess.run(cmd, cwd=root).returncode)  # noqa: S603

        if any(exit_codes):
            raise typer.Exit(1)


# ── doctor ────────────────────────────────────────────────────────────────────


def register_doctor(app: typer.Typer) -> None:
    @app.command("doctor")
    def dev_doctor() -> None:
        """Check that all required tools, keys, and ports are available."""
        root = find_root()
        ok = True

        def _check(label: str, check_fn: Callable[[], object], detail: str = "") -> None:
            nonlocal ok
            try:
                passed = bool(check_fn())
            except Exception as exc:
                passed = False
                detail = str(exc)
            symbol = "[green]✓[/green]" if passed else "[red]✗[/red]"
            suffix = f" [dim]{detail}[/dim]" if detail else ""
            console.print(f"  {symbol}  {label}{suffix}")
            if not passed:
                ok = False

        console.print("[bold cyan]─── Tools ───────────────────────────────────[/bold cyan]")
        _check("python  (uv run python)", lambda: shutil.which("uv") or shutil.which("python3"))
        _check("pnpm", lambda: shutil.which("pnpm"))
        _check("node", lambda: shutil.which("node"))
        _check("pm2", lambda: find_pm2())
        _check("git", lambda: shutil.which("git"))
        _check("docker (optional)", lambda: shutil.which("docker") or True)

        # Python version
        py_ver = sys.version_info
        py_ok = py_ver >= (3, 12)
        _check(
            f"python >= 3.12  (found {py_ver.major}.{py_ver.minor}.{py_ver.micro})",
            lambda: py_ok,
        )

        console.print("[bold cyan]─── Keys ────────────────────────────────────[/bold cyan]")
        _check("keys/server.key", lambda: (root / "keys" / "server.key").exists())
        _check("keys/client.key", lambda: (root / "keys" / "client.key").exists())
        _check(
            "keys/allowed/client.pub", lambda: (root / "keys" / "allowed" / "client.pub").exists()
        )

        console.print("[bold cyan]─── Config files ────────────────────────────[/bold cyan]")
        _check("config/dev-server.toml", lambda: (root / "config" / "dev-server.toml").exists())
        _check("config/dev-client.toml", lambda: (root / "config" / "dev-client.toml").exists())
        _check(
            f"{PM2_CONFIG_FILE}",
            lambda: (root / PM2_CONFIG_FILE).exists(),
            "(generated by 'dev up' if missing)",
        )

        console.print("[bold cyan]─── Ports (should be free) ──────────────────[/bold cyan]")
        for name, cfg in COMPONENTS.items():
            color = LOG_COLORS.get(name, "white")
            for label, port in [("port", cfg.get("port")), ("api", cfg.get("api_port"))]:
                if not port:
                    continue
                in_use = port_in_use(port)
                sym = "[yellow]⚠ in use[/yellow]" if in_use else "[green]✓ free[/green]"
                console.print(f"  {sym}  [{color}]{name}[/{color}] {label} [dim]:{port}[/dim]")

        console.print("[bold cyan]─── PM2 processes ───────────────────────────[/bold cyan]")
        _pm2_path = find_pm2()
        if _pm2_path:
            try:
                procs = pm2_list(root)
                if procs:
                    for proc in procs:
                        name = proc.get("name", "?")
                        status = pm2_status_str(proc)
                        console.print(f"  [dim]{name}[/dim]  {status}")
                else:
                    console.print("  [dim]no umbra-* processes managed by PM2[/dim]")
            except DevError as e:
                console.print(f"  [yellow]pm2 list failed: {e}[/yellow]")
        else:
            console.print("  [dim]pm2 not installed — skipping[/dim]")

        console.print()
        if ok:
            console.print("[bold green]All checks passed.[/bold green]")
        else:
            console.print(
                "[bold yellow]Some checks failed.[/bold yellow]  "
                "Run [cyan]umbra dev setup[/cyan] to initialize keys and configs."
            )
            raise typer.Exit(1)


# ── registration helper ───────────────────────────────────────────────────────


def register_all(app: typer.Typer) -> None:
    """Register every dev subcommand onto *app*."""
    register_up(app)
    register_down(app)
    register_ps(app)
    register_logs(app)
    register_restart(app)
    register_test(app)
    register_lint(app)
    register_typecheck(app)
    register_build(app)
    register_doctor(app)
