"""Log-file tailing for the dev stack — merged multi-component output."""

from __future__ import annotations

import contextlib
from pathlib import Path
import queue
import re
import sys
import threading
import time

from rich.console import Console
from rich.markup import escape as _markup_escape

from ._const import DEV_COMPONENT_CONFIGS, DEV_LOG_DIR, LEVEL_COLORS, LOG_COLORS

console = Console()
err_console = Console(stderr=True, style="bold red")

# ── Regex patterns ────────────────────────────────────────────────────────────

# Matches the level token produced by structlog's ConsoleRenderer, e.g. [info  ]
_LOG_LEVEL_RE = re.compile(r"\[(trace|debug|info|warning|warn|error|critical)\s*\]", re.IGNORECASE)

# ANSI CSI escape sequences that may appear in raw log content.
_LOG_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mGKHFACBDJsurSTLMlhp]")


# ── Low-level helpers ─────────────────────────────────────────────────────────


def sanitize_line(line: str) -> str:
    """Strip ANSI escapes and escape Rich markup characters from *line*."""
    return _markup_escape(_LOG_ANSI_RE.sub("", line))


def print_log_line(
    name: str,
    raw_line: str,
    prefix_color: str,
    no_prefix: bool,
    use_color: bool,
    label_width: int = 8,
) -> None:
    """Render one log line to the terminal.

    When *use_color* is True (interactive TTY), applies Rich colour markup
    for the component prefix and the log-level token.  When False (piped /
    redirected), writes plain text so tools like ``grep`` and ``less`` work.
    """
    clean = sanitize_line(raw_line)
    if use_color:
        m = _LOG_LEVEL_RE.search(clean)
        line_color = LEVEL_COLORS.get(m.group(1).lower(), "") if m else ""
        prefix = "" if no_prefix else f"[{prefix_color}]{name:<{label_width}}[/{prefix_color}] │ "
        if line_color:
            console.print(f"{prefix}[{line_color}]{clean}[/{line_color}]")
        else:
            console.print(f"{prefix}{clean}")
    else:
        prefix = "" if no_prefix else f"{name:<{label_width}} \u2502 "
        line = f"{prefix}{clean}\n"
        sys.stdout.buffer.write(line.encode(sys.stdout.encoding or "utf-8", errors="replace"))
        sys.stdout.flush()


# ── File-tail thread ──────────────────────────────────────────────────────────


def _tail_file_into_queue(
    name: str,
    log_file: Path,
    q: queue.Queue[tuple[str, str] | None],
    lines: int,
    stop: threading.Event,
) -> None:
    """Read the last *lines* of *log_file*, then stream new lines into *q*.

    Each item pushed is ``(component_name, line_text)``.
    Silently exits on :class:`OSError` (e.g. file deleted while following).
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


# ── Public API ────────────────────────────────────────────────────────────────


def resolve_log_file(root: Path, name: str) -> Path | None:
    """Return the best log-file path for a dev component.

    Priority:
    1. ``general.log.file`` from the component's TOML config (structured log).
    2. ``.umbra-dev-logs/<name>.log`` — subprocess capture / web fallback.

    Returns ``None`` when no file can be located.
    """
    cfg_rel = DEV_COMPONENT_CONFIGS.get(name)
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
    fallback = root / DEV_LOG_DIR / f"{name}.log"
    return fallback if fallback.exists() else None


def follow_log_files(
    targets: list[tuple[str, Path]],
    lines: int = 50,
    follow: bool = True,
    no_prefix: bool = False,
) -> None:
    """Display and optionally live-tail one or more log files in a merged stream.

    *targets*: list of ``(component_name, log_path)`` pairs.
    *lines*: number of historical lines to show before following.
    *follow*: if True, keeps reading; press Ctrl+C to stop.
    *no_prefix*: omit the per-component name prefix.

    Uses a background daemon thread per file pushing lines into a shared
    queue (same approach as ``tail -f`` with multiplexing).
    """
    use_color = console.is_terminal

    # Fast path: single file, no follow — read and exit immediately.
    if not follow and len(targets) == 1:
        name, lf = targets[0]
        try:
            content = lf.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            err_console.print(f"Cannot read {lf}: {exc}")
            return
        color = LOG_COLORS.get(name, "white")
        for line in content[-lines:]:
            print_log_line(name, line, color, no_prefix, use_color)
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
                        try:
                            remaining = log_q.get_nowait()
                        except queue.Empty:
                            break
                        if remaining is None:
                            break
                        rname, rline = remaining
                        rcolor = LOG_COLORS.get(rname, "white")
                        print_log_line(rname, rline, rcolor, no_prefix, use_color, label_width)
                    break
                continue
            if item is None:
                break
            name, line = item
            color = LOG_COLORS.get(name, "white")
            print_log_line(name, line, color, no_prefix, use_color, label_width)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        for t in threads:
            t.join(timeout=0.5)
