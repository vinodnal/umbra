"""Umbra structured logging setup.

Uses structlog for all logging. Outputs JSON in production, colored console in dev.
Loggers are context-bound — they automatically carry transport name, session ID, etc.

Usage::

    from umbra.common.logging import get_logger

    log = get_logger(__name__)
    log.info("transport.connected", transport="whatsapp", latency_ms=123)

    # Bind context for a session:
    session_log = log.bind(session_id="abc123", transport="whatsapp")
    session_log.warning("rate_limit", retry_after=60)
"""

from __future__ import annotations

import contextlib
import logging
import sys
from typing import Any, Protocol, cast

import structlog


def _register_trace_level() -> None:
    """Patch trace (level 5) into structlog at import time.

    structlog 25.x only knows levels 10-50; it has no ``.trace()`` method on
    its ``FilteringBoundLogger`` classes.  We add it by:
    1. Registering level 5 with stdlib logging and structlog's internal maps.
    2. Adding ``PrintLogger.trace`` so ``_proxy_to_logger("trace", …)`` works.
    3. Patching ``.trace()`` onto every pre-built ``FilteringBoundLogger``.
    4. Building and registering a ``FilteringBoundLogger`` at level 5 so that
       ``configure_logging(level="trace")`` also works.
    """
    try:
        import structlog._native as _native
    except Exception:
        # If structlog internals are unavailable, skip patching — runtime will
        # still work without a `.trace()` convenience method.
        return

    _TRACE = 5
    _NAME = "trace"

    # If already registered, nothing to do. Use getattr to avoid mypy attr warnings.
    try:
        level_to_name = getattr(_native, "LEVEL_TO_NAME", None)
        if level_to_name is not None and _TRACE in level_to_name:
            return
    except Exception:
        # If the expected internals aren't present, abort safely.
        return

    # 1 — stdlib + structlog internal maps (guarded)
    logging.addLevelName(_TRACE, _NAME.upper())
    with contextlib.suppress(Exception):
        getattr(_native, "LEVEL_TO_NAME", {})[_TRACE] = _NAME
        getattr(_native, "NAME_TO_LEVEL", {})[_NAME] = _TRACE

    # 2 — Ensure PrintLogger has a trace alias so _proxy_to_logger works
    if hasattr(structlog, "PrintLogger") and hasattr(structlog.PrintLogger, "msg"):
        with contextlib.suppress(Exception):
            cast("Any", structlog.PrintLogger).trace = structlog.PrintLogger.msg

    # 3 — Add .trace() to FilteringBoundLogger classes in the registry.
    def _active(n: str) -> Any:
        def _meth(self: Any, event: str | None = None, **kw: Any) -> Any:
            return self._proxy_to_logger(n, event, **kw)

        return _meth

    def _nop(self: Any, event: str | None = None, **kw: Any) -> Any:
        return None

    with contextlib.suppress(Exception):
        lv_map = getattr(_native, "LEVEL_TO_FILTERING_LOGGER", {})
        for min_lv, cls in list(lv_map.items()):
            with contextlib.suppress(Exception):
                cast("Any", cls).trace = _active(_NAME) if min_lv <= _TRACE else _nop

    # 4 — Register a FilteringBoundLogger factory for level 5 if available
    with contextlib.suppress(Exception):
        maker = getattr(_native, "_make_filtering_bound_logger", None)
        if maker is not None:
            getattr(_native, "LEVEL_TO_FILTERING_LOGGER", {})[_TRACE] = maker(_TRACE)


_register_trace_level()


class UmbraLogger(Protocol):
    """Logger interface that includes the custom ``trace`` level (level 5).

    All Umbra loggers implement this protocol; callers MUST use
    ``get_logger()`` rather than constructing loggers directly so that the
    concrete implementation (structlog + make_filtering_bound_logger) is
    always used.
    """

    def trace(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def debug(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def info(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def warning(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def warn(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def error(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def critical(self, event: str | None = None, *args: Any, **kw: Any) -> Any: ...
    def bind(self, **kw: Any) -> UmbraLogger: ...
    def unbind(self, *keys: str) -> UmbraLogger: ...
    def new(self, **kw: Any) -> UmbraLogger: ...


def configure_logging(level: str = "info", fmt: str = "console") -> None:
    """Configure structlog and stdlib logging. Call once at startup.

    Args:
        level: Logging level (trace/debug/info/warn/error).
        fmt: Output format — "console" for human-readable, "json" for machine-readable.
    """
    # On Windows the default console codec (cp1252) cannot encode the box-drawing
    # characters emitted by structlog's ConsoleRenderer.  Reconfigure stdout/stderr
    # to UTF-8 so those characters are always printable.
    for _stream in (sys.stdout, sys.stderr):
        if _stream is not None and hasattr(_stream, "reconfigure"):
            with contextlib.suppress(Exception):
                _stream.reconfigure(encoding="utf-8", errors="replace")

    log_level = _parse_level(level)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.ExceptionRenderer(),
    ]

    if fmt == "json":
        renderer: Any = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(
            colors=sys.stderr.isatty(),
            exception_formatter=structlog.dev.plain_traceback,
        )

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )

    # Also configure stdlib logging so third-party libs go through structlog
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stderr,
        level=log_level,
    )
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("websockets").setLevel(logging.WARNING)


def get_logger(name: str) -> UmbraLogger:
    """Get a structlog logger for the given name (usually __name__)."""
    from typing import cast

    return cast("UmbraLogger", structlog.get_logger().bind(logger=name))


def _parse_level(level: str) -> int:
    mapping = {
        "trace": 5,
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "warn": logging.WARNING,
        "warning": logging.WARNING,
        "error": logging.ERROR,
    }
    return mapping.get(level.lower(), logging.INFO)
