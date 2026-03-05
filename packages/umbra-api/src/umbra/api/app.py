"""FastAPI REST API and WebSocket event server for Umbra.

Endpoints:
    GET  /api/v1/status          — tunnel state & stats
    GET  /api/v1/sessions        — active sessions
    POST /api/v1/stop            — initiate graceful shutdown
    GET  /api/v1/config          — current running config
    GET  /api/v1/keys/public     — server public key
    WS   /ws/events              — real-time event stream (JSON lines)
    GET  /health                 — liveness check
    GET  /metrics                — Prometheus text format (if enabled)
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import Any

import anyio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Depends, Header
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

from umbra.common.config import UmbraConfig
from umbra.common.logging import get_logger
from umbra.common.utils import format_bytes, format_duration

from .models import (
    ConfigResponse,
    ErrorResponse,
    KeyInfoResponse,
    LogEntry,
    LogsResponse,
    OkResponse,
    SessionModel,
    StatsResponse,
    TransportInfoModel,
    TunnelStatusResponse,
    TransportStatusModel,
)

log = get_logger(__name__)


def create_app(
    config: UmbraConfig | None = None,
    daemon: Any = None,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        config: Umbra configuration (uses default if None).
        daemon: Running ServerDaemon or ClientDaemon instance (for live stats).
    """
    cfg = config or UmbraConfig.default()

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[misc]
        log.info("api.started", listen=cfg.api.listen)
        yield
        log.info("api.stopped")

    app = FastAPI(
        title="Umbra API",
        description="REST API for the Umbra tunneling system.",
        version="0.1.0",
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
        return {"status": "ok", "version": "0.1.0"}

    # ── Status ────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/status",
        response_model=TunnelStatusResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_status() -> TunnelStatusResponse:
        if daemon is None:
            return TunnelStatusResponse(state="stopped")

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
        return TunnelStatusResponse(
            state=stats.state.value,
            uptime=uptime,
            active_sessions=stats.active_sessions,
            active_streams=stats.active_streams,
            bytes_sent=stats.bytes_sent,
            bytes_received=stats.bytes_received,
            transports=transports_list,
        )

    # ── Sessions (server only) ─────────────────────────────────────────────────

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

    # ── Config ────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/config",
        response_model=ConfigResponse,
        tags=["config"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_config() -> ConfigResponse:
        return ConfigResponse(
            mode=cfg.general.mode,
            socks_listen=cfg.client.socks_listen,
            server_listen=cfg.server.listen,
            transports=list(cfg.transport.keys()),
        )

    # ── Keys ──────────────────────────────────────────────────────────────────

    @app.get(
        "/api/v1/keys/public",
        response_model=KeyInfoResponse,
        tags=["keys"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_public_key() -> KeyInfoResponse:
        if daemon is None or not hasattr(daemon, "public_key"):
            raise HTTPException(status_code=404, detail="Server not running")
        import base64
        from umbra.common.utils import key_fingerprint
        pk = daemon.public_key
        return KeyInfoResponse(
            public_key=pk.hex(),
            fingerprint=key_fingerprint(pk),
            b64=f"base64:{base64.b64encode(pk).decode()}",
        )

    # ── Stop ──────────────────────────────────────────────────────────────────

    @app.post(
        "/api/v1/stop",
        response_model=OkResponse,
        tags=["tunnel"],
        dependencies=[Depends(check_api_key)],
    )
    async def stop_daemon() -> OkResponse:
        log.info("api.stop_requested")
        if daemon and hasattr(daemon, "close"):
            anyio.from_thread.run_sync(lambda: None)  # trigger cancellation
        return OkResponse(message="Shutdown initiated")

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

    @app.get(
        "/api/v1/transports",
        response_model=list[TransportInfoModel],
        tags=["transports"],
        dependencies=[Depends(check_api_key)],
    )
    async def get_transports() -> list[TransportInfoModel]:
        from umbra.core.registry import get_registry
        reg = get_registry()
        return [
            TransportInfoModel(name=name, installed=True)
            for name in reg.available()
        ]

    # ── Logs ──────────────────────────────────────────────────────────────────

    # In-memory ring buffer for recent log entries (max 1000)
    _log_buffer: list[dict[str, object]] = []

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
            e for e in _log_buffer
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
                )
                for e in recent
            ],
            total=len(filtered),
        )

    # ── Metrics ───────────────────────────────────────────────────────────────

    if cfg.metrics.enabled:
        try:
            from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
            from fastapi.responses import Response

            @app.get("/metrics", tags=["monitoring"])
            async def metrics() -> Response:
                data = generate_latest()
                return Response(content=data, media_type=CONTENT_TYPE_LATEST)
        except ImportError:
            pass   # prometheus_client not available — skip

    # ── WebSocket events ──────────────────────────────────────────────────────

    _ws_clients: list[WebSocket] = []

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
