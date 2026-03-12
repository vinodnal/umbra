"""``umbra.cli.dev`` — Dev-stack subpackage.

Exports:
  dev_app         — Typer sub-application mounted as ``umbra dev``
  _follow_log_files — Internal alias used by ``umbra.cli.main`` module
"""

from __future__ import annotations

import typer

from ._commands import register_all
from ._logs import follow_log_files
from ._logs import sanitize_line as _sanitize_line
from ._setup import register_setup

# ── Build the typer app ───────────────────────────────────────────────────────

dev_app = typer.Typer(
    name="dev",
    help="Development-stack management commands (start, stop, logs, test, lint, …).",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

# Register all commands
register_setup(dev_app)
register_all(dev_app)

# Alias used by main.py:  from umbra.cli.dev import _follow_log_files, dev_app
_follow_log_files = follow_log_files

__all__ = ["_follow_log_files", "_sanitize_line", "dev_app"]
