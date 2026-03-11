"""FastAPI REST API and WebSocket event server for Umbra.

Endpoints:
    GET  /api/v1/status                        — tunnel state & stats
    GET  /api/v1/sessions                      — active sessions
    POST /api/v1/sessions/{id}/disconnect      — force-disconnect a session
    POST /api/v1/start                         — request daemon start
    POST /api/v1/stop                          — initiate graceful shutdown
    POST /api/v1/restart                       — signal daemon to stop (process manager restarts)
    GET  /api/v1/config                        — current running config (raw TOML + parsed)
    PUT  /api/v1/config                        — update config (write to umbra.toml)
    POST /api/v1/config/validate               — validate umbra.toml on disk
    POST /api/v1/config/reload                 — hot-reload config (log level, API key, etc.)
    GET  /api/v1/config/schema                 — config section schemas for form UI
    GET  /api/v1/config/section/{section}      — values + schema for one config section
    PUT  /api/v1/config/section/{section}      — partial update one config section
    GET  /api/v1/keys/public                   — server public key
    GET  /api/v1/logs                          — recent log entries (ring buffer)
    GET  /api/v1/stats                         — detailed stats
    GET  /api/v1/transports                    — installed transports with enabled state
    GET  /api/v1/transports/{name}             — single transport detail + live stats
    POST /api/v1/transports/{name}/enable      — enable transport in config
    POST /api/v1/transports/{name}/disable     — disable transport in config
    POST /api/v1/transports/{name}/restart     — restart live transport instance
    GET  /api/v1/transports/{name}/config      — transport-specific config fields
    PUT  /api/v1/transports/{name}/config      — update transport config fields
    GET  /api/v1/transports/{name}/schema      — transport config field schema (UI form)
    WS   /ws/events                            — real-time event stream (JSON lines, server push)
    GET  /health                               — liveness check
    GET  /metrics                              — Prometheus text format (if enabled)
"""

from __future__ import annotations

from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
import logging as _stdlib_logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from umbra.common.config import UmbraConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.utils import format_bytes, format_duration
from umbra.common.version import get_version

from .models import (
    ConfigFieldSchema,
    ConfigResponse,
    ConfigSectionResponse,
    ConfigSectionSchema,
    ConfigSectionUpdateRequest,
    ConfigUpdateRequest,
    FullConfigSchemaResponse,
    KeyInfoResponse,
    LogEntry,
    LogsResponse,
    OkResponse,
    SessionModel,
    StatsResponse,
    TransportConfigRequest,
    TransportDetailModel,
    TransportFieldSchema,
    TransportInfoModel,
    TransportSchemaResponse,
    TransportStatusModel,
    TunnelStatusResponse,
    ValidateConfigResponse,
)

log = get_logger(__name__)

# ── In-memory log ring buffer ─────────────────────────────────────────────────

_log_buffer: list[dict[str, object]] = []
_MAX_LOGS = 1_000


def _make_buffer_proc() -> Any:  # noqa: ANN401
    """Return a structlog processor that appends entries to *_log_buffer*."""

    def _proc(logger: object, method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        entry: dict[str, object] = {
            "timestamp": str(event_dict.get("timestamp", "")),
            "level": method,
            "message": str(event_dict.get("event", "")),
            "event": str(event_dict.get("event", "")),
        }
        for k, v in event_dict.items():
            if k not in ("timestamp", "event"):
                with suppress(Exception):
                    entry[k] = str(v)
        _log_buffer.append(entry)
        if len(_log_buffer) > _MAX_LOGS:
            del _log_buffer[0]
        return event_dict

    return _proc


class _StdlibLogHandler(_stdlib_logging.Handler):
    """Stdlib logging handler that feeds uvicorn/fastapi logs into *_log_buffer*."""

    def emit(self, record: _stdlib_logging.LogRecord) -> None:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname.lower(),
            "message": self.format(record),
            "event": self.format(record),
            "logger": record.name,
        }
        _log_buffer.append(entry)
        if len(_log_buffer) > _MAX_LOGS:
            del _log_buffer[0]


# ── Config section schema helpers (module-level so endpoints can share them) ──

# Qualified field names that support hot-reload without a daemon restart.
_CONFIG_HOT_RELOAD: frozenset[str] = frozenset(
    {"general.log.level", "api.api_key", "api.cors_origins", "server.allowed_keys_dir"}
)
# Token substrings that flag a field as sensitive (masked in the UI).
_CONFIG_SENSITIVE: frozenset[str] = frozenset({"password", "api_key", "token", "secret", "cookie"})


def _resolve_ref(ref_path: str, defs: dict[str, Any]) -> dict[str, Any]:
    """Look up a ``$ref`` path like ``#/$defs/LogLevel`` in *defs*."""
    result = defs.get(ref_path.split("/")[-1], {})
    return result if isinstance(result, dict) else {}


def _non_null_branch(anyof: list[dict[str, Any]], defs: dict[str, Any]) -> dict[str, Any]:
    """Return the first non-null branch of an ``anyOf``, resolving ``$ref`` if needed."""
    for branch in anyof:
        if branch.get("type") == "null":
            continue
        if "$ref" in branch:
            return _resolve_ref(branch["$ref"], defs)
        return branch
    return {}


def _resolve_fdef(fdef: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    """Resolve a top-level ``$ref`` in *fdef*, merging description/default from the original."""
    if "$ref" not in fdef:
        return fdef
    ref_def = _resolve_ref(fdef["$ref"], defs)
    merged = dict(ref_def)
    for key in ("description", "default", "title", "examples"):
        if key in fdef:
            merged[key] = fdef[key]
    return merged


def _effective_type(fdef: dict[str, Any], defs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return ``(type_string, non_null_anyOf_branch)`` for a field definition."""
    ftype = fdef.get("type", "")
    anyof: list[dict[str, Any]] = fdef.get("anyOf", [])
    non_null: dict[str, Any] = {}
    if not ftype and anyof:
        non_null = _non_null_branch(anyof, defs)
        ftype = non_null.get("type", "string")
    return (ftype or "string", non_null)


def _build_one_field(
    section_name: str,
    dotted_name: str,
    leaf_name: str,
    fdef: dict[str, Any],
    defs: dict[str, Any],
    required_list: list[str],
) -> ConfigFieldSchema:
    """Build one ``ConfigFieldSchema`` from an already-resolved field definition."""
    ftype, non_null = _effective_type(fdef, defs)
    qualified = f"{section_name}.{dotted_name}"
    enum: list[Any] | None = fdef.get("enum") or non_null.get("enum") or None
    pattern: str | None = fdef.get("pattern") or non_null.get("pattern") or None
    minimum: float | None = (
        fdef.get("minimum")
        if fdef.get("minimum") is not None
        else fdef.get("exclusiveMinimum")
        if fdef.get("exclusiveMinimum") is not None
        else non_null.get("minimum")
    )
    maximum: float | None = (
        fdef.get("maximum")
        if fdef.get("maximum") is not None
        else fdef.get("exclusiveMaximum")
        if fdef.get("exclusiveMaximum") is not None
        else non_null.get("maximum")
    )
    return ConfigFieldSchema(
        type=ftype,
        title=str(fdef.get("title", leaf_name.replace("_", " ").title())),
        description=str(fdef.get("description", "")),
        default=fdef.get("default"),
        enum=enum,
        pattern=pattern,
        minimum=minimum,
        maximum=maximum,
        required=leaf_name in required_list,
        hot_reload=qualified in _CONFIG_HOT_RELOAD,
        sensitive=any(tok in dotted_name.lower() for tok in _CONFIG_SENSITIVE),
    )


def _build_section_schema(
    section_name: str,
    model_cls: type[Any],
    title: str,
    description: str = "",
) -> ConfigSectionSchema:
    """Build a ``ConfigSectionSchema`` from a Pydantic model class.

    Handles ``$ref`` resolution, ``anyOf`` nullable fields, nested sub-models
    (flattened with dot-notation keys so env-var overrides match directly),
    and enum / range constraints taken from Pydantic's JSON-schema output.
    """
    raw = model_cls.model_json_schema()
    defs: dict[str, Any] = raw.get("$defs", {})
    props: dict[str, Any] = raw.get("properties", {})
    required_list: list[str] = raw.get("required", [])
    fields: dict[str, ConfigFieldSchema] = {}

    for fname, fdef in props.items():
        resolved = _resolve_fdef(fdef, defs)
        ftype, _ = _effective_type(resolved, defs)

        if ftype == "object" and "properties" in resolved:
            # Flatten nested sub-model (e.g. GeneralConfig.log → log.level, log.format, log.file)
            sub_required: list[str] = resolved.get("required", [])
            for sname, sdef in resolved["properties"].items():
                sdef_r = _resolve_fdef(sdef, defs)
                dotted = f"{fname}.{sname}"
                fields[dotted] = _build_one_field(
                    section_name, dotted, sname, sdef_r, defs, sub_required
                )
        else:
            fields[fname] = _build_one_field(
                section_name, fname, fname, resolved, defs, required_list
            )

    return ConfigSectionSchema(
        section=section_name,
        title=title,
        description=description,
        fields=fields,
        requires_restart=not all(f.hot_reload for f in fields.values()),
    )


def create_app(
    config: UmbraConfig | None = None,
    daemon: Any = None,  # noqa: ANN401
) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        config: Umbra configuration (uses default if None).
        daemon: Running ServerDaemon or ClientDaemon instance (for live stats).
    """
    cfg = config or UmbraConfig.default()

    # ── Install log capture ────────────────────────────────────────────────────
    # 1. Inject a structlog processor that writes to the ring buffer.
    try:
        import structlog as _structlog

        _current = _structlog.get_config()
        _procs = list(_current.get("processors", []))
        _procs.insert(max(0, len(_procs) - 1), _make_buffer_proc())
        _structlog.configure(
            processors=_procs,
            wrapper_class=_current.get("wrapper_class"),
            context_class=_current.get("context_class", dict),
            logger_factory=_current.get("logger_factory"),
            cache_logger_on_first_use=False,
        )
    except Exception:  # noqa: S110
        pass
    # 2. Also capture stdlib logging (uvicorn access/error, fastapi, etc.).
    _handler = _StdlibLogHandler()
    _handler.setLevel(_stdlib_logging.DEBUG)
    if not any(isinstance(h, _StdlibLogHandler) for h in _stdlib_logging.root.handlers):
        _stdlib_logging.root.addHandler(_handler)

    # ── WebSocket client registry + broadcast helper ───────────────────────────

    _ws_clients: list[WebSocket] = []

    async def _broadcast(event_type: str, data: dict[str, Any] | None = None) -> None:
        """Send a JSON event to all connected WebSocket clients."""
        import json as _json

        payload = _json.dumps({"type": event_type, **(data or {})})
        dead: list[WebSocket] = []
        for ws in list(_ws_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            with suppress(ValueError):
                _ws_clients.remove(ws)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        import anyio

        log.info("api.started", listen=cfg.api.listen, mode=cfg.general.mode)

        async def _push_status() -> None:
            """Periodically broadcast status snapshots to all WS clients."""
            while True:
                await anyio.sleep(5)
                if not _ws_clients or daemon is None:
                    continue
                try:
                    stats = daemon.stats
                    await _broadcast(
                        "status_update",
                        {
                            "state": stats.state.value,
                            "active_sessions": stats.active_sessions,
                            "active_streams": stats.active_streams,
                            "bytes_sent": stats.bytes_sent,
                            "bytes_received": stats.bytes_received,
                        },
                    )
                except Exception:  # noqa: S110
                    pass

        async with anyio.create_task_group() as tg:
            tg.start_soon(_push_status)
            yield
            tg.cancel_scope.cancel()

        log.info("api.stopped")

    app = FastAPI(
        title="Umbra API",
        description="REST API for the Umbra tunneling system.",
        version=get_version(),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.api.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API key dependency
    api_key = cfg.api.api_key

    def check_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if api_key and x_api_key != api_key:
            raise HTTPException(status_code=401, detail="Invalid API key")

    # ── Health ────────────────────────────────────────────────────────────────

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": get_version()}

    # ── Status ────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/status",
        response_model=TunnelStatusResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_status() -> TunnelStatusResponse:
        if daemon is None:
            return TunnelStatusResponse(state="stopped", mode=cfg.general.mode)

        stats = daemon.stats
        transports_list = [
            TransportStatusModel(
                name=str(tid),
                status=ts.status.value,
                bytes_sent=ts.bytes_sent,
                bytes_received=ts.bytes_received,
                latency_ms=ts.latency_ms,
                connected_at=ts.connected_at,
            )
            for tid, ts in stats.transport_stats.items()
        ]
        uptime = format_duration(stats.uptime_seconds) if stats.uptime_seconds else None

        mode = cfg.general.mode
        socks_listen: str | None = None
        http_listen: str | None = None
        reconnect_attempts: int = 0
        server_peer_key_b64: str | None = None

        if mode == "client":
            import base64 as _b64

            socks_listen = cfg.client.socks_listen or None
            http_listen = cfg.client.http_listen or None
            reconnect_attempts = getattr(daemon, "_reconnect_attempts", 0)
            spk = getattr(daemon, "_server_public", None)
            if spk and any(spk):
                server_peer_key_b64 = f"base64:{_b64.b64encode(spk).decode()}"

        return TunnelStatusResponse(
            state=stats.state.value,
            mode=mode,
            uptime=uptime,
            active_sessions=stats.active_sessions,
            active_streams=stats.active_streams,
            bytes_sent=stats.bytes_sent,
            bytes_received=stats.bytes_received,
            transports=transports_list,
            socks_listen=socks_listen,
            http_listen=http_listen,
            reconnect_attempts=reconnect_attempts,
            server_peer_key_b64=server_peer_key_b64,
        )

    # ── Sessions ──────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/sessions",
        response_model=list[SessionModel],
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_sessions() -> list[SessionModel]:
        if daemon is None or not hasattr(daemon, "_sessions"):
            return []
        return [
            SessionModel(
                session_id=s.session_id,
                client_fingerprint=s.client_fingerprint,
                transport=s.transport_id,
                remote_addr=s.remote_addr,
                active_streams=s.active_streams,
                bytes_sent=s.bytes_sent,
                bytes_received=s.bytes_received,
                uptime=s.uptime,
            )
            for s in daemon._sessions.all()
        ]

    @app.post(
        "/api/v1/sessions/{session_id}/disconnect",
        response_model=OkResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def disconnect_session(
        session_id: str,
        background_tasks: BackgroundTasks,
    ) -> OkResponse:
        if daemon is None or not hasattr(daemon, "_sessions"):
            raise HTTPException(status_code=404, detail="Session not found")
        sess_store = daemon._sessions
        session = sess_store.get(session_id) if hasattr(sess_store, "get") else None
        if session is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
        # Schedule cancellation after the response is sent so the client receives 200.
        background_tasks.add_task(session.close)
        log.info("api.session_disconnected", session_id=session_id)
        return OkResponse(message=f"Session {session_id} disconnected")

    # ── Config ────────────────────────────────────────────────────────────────

    def _find_config_path() -> str | None:
        """Return path to the active config file, or None.

        Prefers the path tracked by ConfigManager (the file that was actually
        loaded via --config), then falls back to the standard search locations.
        """
        from pathlib import Path

        from umbra.common.config import get_config_manager
        from umbra.common.errors import ConfigError

        try:
            return str(get_config_manager().path)
        except ConfigError:
            pass

        candidates = ["umbra.toml", str(Path.home() / ".config/umbra/umbra.toml")]
        for candidate in candidates:
            if Path(candidate).exists():
                return candidate
        return None

    @app.get(
        "/api/v1/config",
        response_model=ConfigResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_config() -> ConfigResponse:
        import tomllib

        raw = ""
        sections: dict[str, Any] = {}
        config_path = _find_config_path()
        if config_path:
            from pathlib import Path

            p = Path(config_path)
            try:
                raw = p.read_text(encoding="utf-8")
                with p.open("rb") as f:
                    sections = tomllib.load(f)
            except Exception:  # noqa: S110
                pass

        return ConfigResponse(
            mode=cfg.general.mode,
            socks_listen=cfg.client.socks_listen,
            server_listen=cfg.server.listen,
            transports=list(cfg.transport.keys()),
            raw=raw,
            sections=sections,
        )

    @app.put(
        "/api/v1/config",
        response_model=OkResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def update_config(body: ConfigUpdateRequest) -> OkResponse:
        """Write raw TOML to umbra.toml and validate it first."""
        from pathlib import Path
        import tomllib

        # Validate TOML parses correctly.
        try:
            parsed = tomllib.loads(body.raw)
            UmbraConfig.model_validate(parsed)
        except (tomllib.TOMLDecodeError, ValueError) as exc:  # TOML or Pydantic error
            raise HTTPException(status_code=422, detail=f"Invalid configuration: {exc}") from exc

        config_path = _find_config_path() or "umbra.toml"
        p = Path(config_path)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body.raw, encoding="utf-8")
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Failed to write config: {exc}") from exc

        log.info("api.config_updated", path=config_path)
        return OkResponse(
            message=f"Configuration saved to {config_path}. Restart the daemon to apply."
        )

    @app.post(
        "/api/v1/config/validate",
        response_model=ValidateConfigResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def validate_config() -> ValidateConfigResponse:
        import tomllib

        config_path = _find_config_path()
        if config_path:
            from pathlib import Path

            p = Path(config_path)
            try:
                with p.open("rb") as f:
                    data = tomllib.load(f)
                UmbraConfig.model_validate(data)
                return ValidateConfigResponse(valid=True, message="Configuration is valid ✓")
            except (OSError, ValueError) as exc:  # TOML read/parse or Pydantic validation error
                return ValidateConfigResponse(valid=False, message=str(exc))
        return ValidateConfigResponse(valid=False, message="No umbra.toml found")

    @app.post(
        "/api/v1/config/reload",
        response_model=OkResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def reload_config() -> OkResponse:
        """Hot-reload select fields from umbra.toml without a full daemon restart.

        Fields that can be reloaded live: general.log.level, api.api_key,
        api.cors_origins, server.allowed_keys_dir.
        All other changes require a daemon restart.
        """
        import tomllib

        config_path = _find_config_path()
        if not config_path:
            raise HTTPException(status_code=404, detail="No umbra.toml found to reload")

        try:
            from pathlib import Path

            with Path(config_path).open("rb") as f:
                data = tomllib.load(f)
            new_cfg = UmbraConfig.model_validate(data)
        except (OSError, ValueError) as exc:  # file I/O, TOML parse, or Pydantic validation failure
            raise HTTPException(status_code=422, detail=f"Invalid config: {exc}") from exc

        reloaded: list[str] = []

        if new_cfg.general.log.level != cfg.general.log.level:
            cfg.general.log.level = new_cfg.general.log.level
            reloaded.append("general.log.level")

        if new_cfg.api.api_key != cfg.api.api_key:
            cfg.api.api_key = new_cfg.api.api_key
            reloaded.append("api.api_key")

        if new_cfg.api.cors_origins != cfg.api.cors_origins:
            cfg.api.cors_origins = new_cfg.api.cors_origins
            reloaded.append("api.cors_origins")

        if new_cfg.server.allowed_keys_dir != cfg.server.allowed_keys_dir:
            cfg.server.allowed_keys_dir = new_cfg.server.allowed_keys_dir
            reloaded.append("server.allowed_keys_dir")

        log.info("api.config_reloaded", fields=reloaded)
        await _broadcast("config_reloaded", {"fields": reloaded})

        msg = (
            f"Hot-reloaded: {', '.join(reloaded)}. Other changes require daemon restart."
            if reloaded
            else "Config re-read — no hot-reloadable fields changed. Restart daemon for other changes."  # noqa: E501
        )
        return OkResponse(message=msg)

    @app.get(
        "/api/v1/config/schema",
        response_model=FullConfigSchemaResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_config_schema() -> FullConfigSchemaResponse:
        """Return JSON schema for all top-level config sections.

        The web UI uses this to render a structured, typed view of the config
        instead of raw JSON dumps. Fields with ``hot_reload=true`` can be applied
        via POST /api/v1/config/reload without restarting the daemon.
        """
        from umbra.common.config import (
            ApiConfig as _ApiConfig,
        )
        from umbra.common.config import (
            ClientConfig as _ClientConfig,
        )
        from umbra.common.config import (
            GeneralConfig as _GeneralConfig,
        )
        from umbra.common.config import (
            MetricsConfig as _MetricsConfig,
        )
        from umbra.common.config import (
            ServerConfig as _ServerConfig,
        )

        sections: dict[str, ConfigSectionSchema] = {
            "general": _build_section_schema(
                "general",
                _GeneralConfig,
                "General",
                "Core daemon settings (mode, private key, logging).",
            ),
            "client": _build_section_schema(
                "client",
                _ClientConfig,
                "Client",
                "Client-mode settings (SOCKS5 proxy, reconnect strategy, server key).",
            ),
            "server": _build_section_schema(
                "server",
                _ServerConfig,
                "Server",
                "Server-mode settings (listen address, allowed keys, session limits).",
            ),
            "api": _build_section_schema(
                "api",
                _ApiConfig,
                "API",
                "REST API settings (listen address, API key, CORS origins).",
            ),
            "metrics": _build_section_schema(
                "metrics",
                _MetricsConfig,
                "Metrics",
                "Prometheus metrics export settings.",
            ),
        }
        return FullConfigSchemaResponse(sections=sections)

    @app.get(
        "/api/v1/config/section/{section}",
        response_model=ConfigSectionResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_config_section(section: str) -> ConfigSectionResponse:
        """Return current values and field schema for one config section."""
        section_model = getattr(cfg, section, None)
        if section_model is None:
            raise HTTPException(status_code=404, detail=f"Unknown section: {section!r}")

        from umbra.common.config import (
            ApiConfig as _ApiCfg,
        )
        from umbra.common.config import (
            ClientConfig as _ClientCfg,
        )
        from umbra.common.config import (
            GeneralConfig as _GeneralCfg,
        )
        from umbra.common.config import (
            MetricsConfig as _MetricsCfg,
        )
        from umbra.common.config import (
            ServerConfig as _ServerCfg,
        )

        _SECTION_META: dict[str, tuple[type[Any], str, str]] = {
            "general": (
                _GeneralCfg,
                "General",
                "Core daemon settings (mode, private key, logging).",
            ),
            "client": (
                _ClientCfg,
                "Client",
                "Client-mode settings (SOCKS5 proxy, reconnect strategy, server key).",
            ),
            "server": (
                _ServerCfg,
                "Server",
                "Server-mode settings (listen address, allowed keys, session limits).",
            ),
            "api": (_ApiCfg, "API", "REST API settings (listen address, API key, CORS origins)."),
            "metrics": (_MetricsCfg, "Metrics", "Prometheus metrics export settings."),
        }
        section_data = section_model.model_dump() if hasattr(section_model, "model_dump") else {}
        meta = _SECTION_META.get(section, (type(section_model), section.capitalize(), ""))
        return ConfigSectionResponse(
            section=section,
            data=section_data,
            schema_=_build_section_schema(section, meta[0], meta[1], meta[2]),
        )

    @app.put(
        "/api/v1/config/section/{section}",
        response_model=OkResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def update_config_section(
        section: str,
        body: ConfigSectionUpdateRequest,
    ) -> OkResponse:
        """Persist a partial update to one config section.

        Applies hot-reloadable fields (log level, API key, CORS, allowed_keys_dir)
        immediately; all other changes are written to the config file but require
        a daemon restart to take effect.
        """
        if getattr(cfg, section, None) is None:
            raise HTTPException(status_code=404, detail=f"Unknown section: {section!r}")

        if not body.data:
            raise HTTPException(status_code=422, detail="data must not be empty")

        from umbra.common.config import get_config_manager
        from umbra.common.errors import ConfigError

        config_path = _find_config_path() or "umbra.toml"
        try:
            mgr = get_config_manager()
            mgr.update(section, body.data)
            config_path = str(mgr.path)
        except ConfigError:
            from pathlib import Path
            import tomllib

            import tomli_w

            from umbra.common.config import (
                ApiConfig as _ApiCfg2,
            )
            from umbra.common.config import (
                ClientConfig as _ClientCfg2,
            )
            from umbra.common.config import (
                GeneralConfig as _GeneralCfg2,
            )
            from umbra.common.config import (
                MetricsConfig as _MetricsCfg2,
            )
            from umbra.common.config import (
                ServerConfig as _ServerCfg2,
            )
            from umbra.common.config import (
                _deep_merge,
            )

            _FALLBACK_MODELS: dict[str, type[Any]] = {
                "general": _GeneralCfg2,
                "client": _ClientCfg2,
                "server": _ServerCfg2,
                "api": _ApiCfg2,
                "metrics": _MetricsCfg2,
            }

            p = Path(config_path)
            try:
                with p.open("rb") as f:
                    raw = tomllib.load(f)
            except Exception:
                raw = {}
            raw.setdefault(section, {})
            merged_section = _deep_merge(raw[section], body.data)
            # Validate the merged section before persisting.
            # Use the validated model's dump (exclude_none=True) when writing so
            # that None-valued Optional fields (e.g. http_listen=null) don't reach
            # tomli_w, which cannot serialise TOML null.
            if section in _FALLBACK_MODELS:
                try:
                    validated = _FALLBACK_MODELS[section].model_validate(merged_section)
                except Exception as val_exc:
                    raise HTTPException(
                        status_code=422, detail=f"Invalid config: {val_exc}"
                    ) from val_exc
                raw[section] = validated.model_dump(exclude_none=True)
            else:
                raw[section] = merged_section
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(tomli_w.dumps(raw).encode())
            # Sync in-memory cfg so subsequent reads and saves see proper typed models.
            import contextlib

            with contextlib.suppress(Exception):
                setattr(cfg, section, _FALLBACK_MODELS[section].model_validate(merged_section))
        except (OSError, ValueError) as exc:  # file I/O, TOML, or Pydantic validation error
            raise HTTPException(status_code=422, detail=f"Invalid config: {exc}") from exc

        # Identify hot-reloadable fields that were touched.
        # cfg is already up-to-date (either via mgr.update() or the fallback block above),
        # so we only need to record which keys changed for the WS broadcast.
        # Do NOT re-assign from raw body.data — that would replace typed Pydantic sub-models
        # (e.g. LogConfig) with plain dicts, corrupting the in-memory config.
        _HOT_RELOAD_FIELDS = {
            "general": ["log"],
            "api": ["api_key", "cors_origins"],
            "server": ["allowed_keys_dir"],
        }
        reloaded: list[str] = []
        for key in _HOT_RELOAD_FIELDS.get(section, []):
            if key in body.data:
                reloaded.append(f"{section}.{key}")

        if reloaded:
            await _broadcast("config_reloaded", {"fields": reloaded})

        log.info("api.config_section_updated", section=section, fields=list(body.data.keys()))
        msg = f"Section '{section}' updated in {config_path}."
        if reloaded:
            msg += f" Applied live: {', '.join(reloaded)}."
        else:
            msg += " Restart the daemon to apply."
        return OkResponse(message=msg)

    # ── Keys ──────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/keys/public",
        response_model=KeyInfoResponse,
        tags=["keys"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_public_key() -> KeyInfoResponse:
        if daemon is None or not hasattr(daemon, "public_key"):
            raise HTTPException(status_code=404, detail="Daemon not running")
        import base64
        from pathlib import Path

        from umbra.common.utils import key_fingerprint

        pk = daemon.public_key
        b64_str = f"base64:{base64.b64encode(pk).decode()}"

        # Client mode: daemon exposes trusted_keys (list of trusted server key descriptions).
        # Server mode: read .pub files from allowed_keys_dir.
        if hasattr(daemon, "trusted_keys"):
            allowed_clients: list[str] = list(daemon.trusted_keys)
        else:
            keys_dir = Path(cfg.server.allowed_keys_dir)
            allowed_clients = (
                [p.stem for p in sorted(keys_dir.glob("*.pub"))] if keys_dir.exists() else []
            )

        return KeyInfoResponse(
            public_key=pk.hex(),
            public_key_b64=b64_str,
            fingerprint=key_fingerprint(pk),
            key_type="X25519",
            allowed_clients=allowed_clients,
            b64=b64_str,
        )

    # ── Start / Stop ──────────────────────────────────────────────────────────

    @app.post(
        "/api/v1/start",
        response_model=OkResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def start_daemon() -> OkResponse:
        log.info("api.start_requested")
        if daemon is not None:
            return OkResponse(message="Daemon is already running")
        await _broadcast("daemon_start_requested", {})
        return OkResponse(message="Start the umbra daemon process to connect")

    @app.post(
        "/api/v1/stop",
        response_model=OkResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def stop_daemon(background_tasks: BackgroundTasks) -> OkResponse:
        log.info("api.stop_requested")
        await _broadcast("daemon_stopping", {})
        if daemon and hasattr(daemon, "close"):
            # Schedule after response so the client receives 200 before the
            # daemon's task group (which includes this uvicorn server) is cancelled.
            background_tasks.add_task(daemon.close)
        return OkResponse(message="Shutdown initiated")

    @app.post(
        "/api/v1/restart",
        response_model=OkResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def restart_daemon(background_tasks: BackgroundTasks) -> OkResponse:
        """Signal the daemon to stop and restart itself."""
        log.info("api.restart_requested")
        await _broadcast("daemon_restarting", {})
        if daemon and hasattr(daemon, "restart"):
            background_tasks.add_task(daemon.restart)
        elif daemon and hasattr(daemon, "close"):
            background_tasks.add_task(daemon.close)
        return OkResponse(message="Restarting daemon…")

    # ── Stats ──────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/stats",
        response_model=StatsResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_stats() -> StatsResponse:
        if daemon is None:
            return StatsResponse(state="stopped")

        stats = daemon.stats
        return StatsResponse(
            state=stats.state.value,
            uptime_seconds=stats.uptime_seconds or 0.0,
            active_sessions=stats.active_sessions,
            active_streams=stats.active_streams,
            bytes_sent=stats.bytes_sent,
            bytes_received=stats.bytes_received,
            bytes_sent_human=format_bytes(stats.bytes_sent),
            bytes_received_human=format_bytes(stats.bytes_received),
        )

    # ── Transports ─────────────────────────────────────────────────────────────

    def _get_live_transport_stats(name: str) -> TransportStatusModel | None:
        """Return live stats for a named transport from the running daemon, if any."""
        if daemon is None:
            return None
        stats = getattr(daemon, "stats", None)
        if stats is None:
            return None
        ts = stats.transport_stats.get(name)
        if ts is None:
            return None
        return TransportStatusModel(
            name=name,
            status=ts.status.value,
            bytes_sent=ts.bytes_sent,
            bytes_received=ts.bytes_received,
            latency_ms=ts.latency_ms,
            connected_at=ts.connected_at,
        )

    def _modify_transport_config(name: str, updates: dict[str, Any]) -> str:
        """Apply *updates* to transport section in the config file and return path."""
        from umbra.common.config import get_config_manager, update_transport_in_toml
        from umbra.common.errors import ConfigError

        try:
            mgr = get_config_manager()
            mgr.update_transport(name, updates)
            return str(mgr.path)
        except ConfigError:
            config_path = _find_config_path() or "umbra.toml"
            update_transport_in_toml(config_path, name, updates)
            return config_path

    @app.get(
        "/api/v1/transports",
        response_model=list[TransportInfoModel],
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_transports() -> list[TransportInfoModel]:
        from umbra.core.registry import get_registry

        reg = get_registry()
        result: list[TransportInfoModel] = []
        for name in reg.available():
            tcfg = cfg.get_transport_config(name)
            result.append(TransportInfoModel(name=name, installed=True, enabled=tcfg.enabled))
        return result

    @app.get(
        "/api/v1/transports/{name}",
        response_model=TransportDetailModel,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_transport_detail(name: str) -> TransportDetailModel:
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        tcfg = cfg.get_transport_config(name)
        live = _get_live_transport_stats(name)

        return TransportDetailModel(
            name=name,
            installed=True,
            enabled=tcfg.enabled,
            status=live.status if live else ("active" if tcfg.enabled else "inactive"),
            bytes_sent=live.bytes_sent if live else 0,
            bytes_received=live.bytes_received if live else 0,
            latency_ms=live.latency_ms if live else None,
            connected_at=live.connected_at if live else None,
            config=tcfg.model_dump(),
        )

    @app.post(
        "/api/v1/transports/{name}/enable",
        response_model=OkResponse,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def enable_transport(name: str) -> OkResponse:
        """Enable a transport in the config file."""
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        config_path = _modify_transport_config(name, {"enabled": True})
        log.info("api.transport_enabled", transport=name, config_path=config_path)
        return OkResponse(message=f"Transport '{name}' enabled. Restart the daemon to apply.")

    @app.post(
        "/api/v1/transports/{name}/disable",
        response_model=OkResponse,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def disable_transport(name: str) -> OkResponse:
        """Disable a transport in the config file."""
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        config_path = _modify_transport_config(name, {"enabled": False})
        log.info("api.transport_disabled", transport=name, config_path=config_path)
        return OkResponse(message=f"Transport '{name}' disabled. Restart the daemon to apply.")

    @app.post(
        "/api/v1/transports/{name}/restart",
        response_model=OkResponse,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def restart_transport(name: str, background_tasks: BackgroundTasks) -> OkResponse:
        """Restart a live transport instance via the transport manager (if daemon running)."""
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        if daemon is None:
            return OkResponse(
                message=f"Daemon not running; transport '{name}' will start when daemon starts."
            )

        # ClientDaemon exposes reconnect_transport() — cancel the current connection
        # so the reconnect loop immediately picks a fresh one.
        reconnect_fn = getattr(daemon, "reconnect_transport", None)
        if reconnect_fn is not None:

            async def _do_reconnect() -> None:
                try:
                    await reconnect_fn(name)
                except (TransportError, OSError, RuntimeError) as exc:  # reconnect failed
                    log.warning("api.transport_restart_failed", transport=name, error=str(exc))

            log.info("api.transport_restart_scheduled", transport=name)
            return OkResponse(message=f"Transport '{name}' restarting — reconnecting immediately.")

        # ServerDaemon is a listener, not a connector; restart the whole daemon instead.
        log.info("api.transport_restart_noop", transport=name, reason="server daemon (listener)")
        return OkResponse(
            message="Transport restart is not applicable for server daemons. Use daemon restart."
        )

    @app.get(
        "/api/v1/transports/{name}/config",
        response_model=dict[str, Any],
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_transport_config_endpoint(name: str) -> dict[str, Any]:
        """Return the config fields for a single transport."""
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        tcfg = cfg.get_transport_config(name)
        return tcfg.model_dump()

    @app.put(
        "/api/v1/transports/{name}/config",
        response_model=OkResponse,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def update_transport_config_endpoint(
        name: str,
        body: TransportConfigRequest,
    ) -> OkResponse:
        """Update config fields for a single transport and persist to umbra.toml."""
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        if not body.config:
            raise HTTPException(status_code=422, detail="config body must not be empty")

        config_path = _modify_transport_config(name, body.config)
        log.info(
            "api.transport_config_updated",
            transport=name,
            fields=list(body.config.keys()),
            config_path=config_path,
        )
        return OkResponse(
            message=f"Transport '{name}' config updated. Restart the daemon to apply."
        )

    @app.get(
        "/api/v1/transports/{name}/schema",
        response_model=TransportSchemaResponse,
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_transport_schema(name: str) -> TransportSchemaResponse:
        """Return a JSON-schema description of every config field for a transport.

        The UI uses this to render a typed form instead of a raw JSON editor.
        Fields are derived from the transport's Pydantic config model.
        """
        from umbra.common.config import get_transport_config_class
        from umbra.core.registry import get_registry

        reg = get_registry()
        if name not in reg.available():
            raise HTTPException(status_code=404, detail=f"Transport '{name}' not found")

        config_cls = get_transport_config_class(name)
        raw_schema = config_cls.model_json_schema()
        properties: dict[str, Any] = raw_schema.get("properties", {})
        required_list: list[str] = raw_schema.get("required", [])

        # Fields whose values should be masked in the UI (passwords, secrets).
        _SENSITIVE = frozenset({"password", "api_key", "api_secret", "token", "secret", "cookie"})

        t_defs: dict[str, Any] = raw_schema.get("$defs", {})
        fields: dict[str, TransportFieldSchema] = {}
        for field_name, field_def in properties.items():
            resolved = _resolve_fdef(field_def, t_defs)
            ftype, non_null = _effective_type(resolved, t_defs)
            t_enum: list[Any] | None = resolved.get("enum") or non_null.get("enum") or None
            t_pattern: str | None = resolved.get("pattern") or non_null.get("pattern") or None
            t_minimum: float | None = (
                resolved.get("minimum")
                if resolved.get("minimum") is not None
                else resolved.get("exclusiveMinimum")
                if resolved.get("exclusiveMinimum") is not None
                else non_null.get("minimum")
            )
            t_maximum: float | None = (
                resolved.get("maximum")
                if resolved.get("maximum") is not None
                else resolved.get("exclusiveMaximum")
                if resolved.get("exclusiveMaximum") is not None
                else non_null.get("maximum")
            )
            fields[field_name] = TransportFieldSchema(
                type=ftype,
                title=str(resolved.get("title", field_name.replace("_", " ").title())),
                description=str(resolved.get("description", "")),
                default=resolved.get("default"),
                enum=t_enum,
                pattern=t_pattern,
                minimum=t_minimum,
                maximum=t_maximum,
                required=field_name in required_list,
                sensitive=any(tok in field_name.lower() for tok in _SENSITIVE),
            )

        return TransportSchemaResponse(name=name, fields=fields)

    # ── Logs ──────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/logs",
        response_model=LogsResponse,
        tags=["monitoring"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_logs(
        n: int = 50,
        level: str = "info",
    ) -> LogsResponse:
        level_order = {"debug": 0, "info": 1, "warning": 2, "error": 3, "critical": 4}
        min_level = level_order.get(level.lower(), 1)
        filtered = [
            e
            for e in _log_buffer
            if level_order.get(str(e.get("level", "info")).lower(), 1) >= min_level
        ]
        recent = filtered[-n:]
        return LogsResponse(
            logs=[
                LogEntry(
                    timestamp=str(e.get("timestamp", "")),
                    level=str(e.get("level", "info")),
                    message=str(e.get("event", e.get("message", ""))),
                    event=str(e.get("event", "")),
                    logger=str(e.get("logger", e.get("_logger", ""))),
                )
                for e in recent
            ],
            total=len(filtered),
        )

    # ── Metrics ───────────────────────────────────────────────────────────────

    if cfg.metrics.enabled:
        try:
            from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

            @app.get("/metrics", tags=["monitoring"])
            async def metrics() -> Response:
                data = generate_latest()
                return Response(content=data, media_type=CONTENT_TYPE_LATEST)
        except ImportError:
            pass  # prometheus_client not available — skip

    # ── WebSocket events ──────────────────────────────────────────────────────

    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        await websocket.accept()
        _ws_clients.append(websocket)
        log.debug("ws.client_connected")
        try:
            while True:
                # Keep alive — client can send pings
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            _ws_clients.remove(websocket)

    app.state.ws_clients = _ws_clients
    app.state.config = cfg
    app.state.daemon = daemon

    return app


async def main() -> None:
    """Entry point for ``umbra-api`` script."""
    import uvicorn

    from umbra.common.config import load_config_or_default

    cfg = load_config_or_default()
    app = create_app(config=cfg)

    host, _, port_str = cfg.api.listen.rpartition(":")
    await uvicorn.Server(
        uvicorn.Config(
            app,
            host=host or "127.0.0.1",
            port=int(port_str),
            log_level=cfg.general.log.level.value.lower(),
        )
    ).serve()


# Module-level app instance for uvicorn / ASGI servers.
# ``uvicorn umbra.api.app:app`` works out of the box.
app = create_app()
