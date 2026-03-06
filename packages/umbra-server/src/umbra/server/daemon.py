"""Umbra server daemon — accepts tunnel connections and relays to destinations.

Flow for each client connection:
    Transport.accept()
    → Noise IK handshake (verify client key)
    → Create Session
    → Multiplexer.accept_stream() loop
        → Parse CONNECT destination
        → StreamHandler.run() — relay to destination TCP
"""

from __future__ import annotations

import base64
import time
from pathlib import Path

import anyio

from umbra.common.config import UmbraConfig
from umbra.common.errors import HandshakeError, TransportError
from umbra.common.logging import configure_logging, get_logger
from umbra.common.types import KeyFingerprint, TransportId, TransportStats, TransportStatus, TunnelState, TunnelStats
from umbra.common.utils import key_fingerprint
from umbra.core.crypto import KeyPair
from umbra.core.registry import get_registry
from umbra.core.tunnel import TunnelServer, TunnelServerSession

from .session import SessionManager
from .stream_handler import StreamHandler

log = get_logger(__name__)


class ServerDaemon:
    """Umbra server daemon.

    Listens on a transport and serves tunnel connections from authenticated clients.

    Usage::

        daemon = ServerDaemon.from_config(cfg)
        await daemon.run()
    """

    def __init__(
        self,
        config: UmbraConfig,
        local_key: KeyPair,
        allowed_keys: set[bytes] | None = None,
    ) -> None:
        self._config = config
        self._local_key = local_key
        self._allowed_keys = allowed_keys
        self._sessions = SessionManager(max_sessions=config.server.max_sessions)
        self._stats = TunnelStats(state=TunnelState.STOPPED)
        self._tunnel_server = TunnelServer(local_key, allowed_keys)
        self._active_transport_id: str = ""
        self._cancel_scope: anyio.CancelScope | None = None

    @classmethod
    def from_config(cls, config: UmbraConfig) -> ServerDaemon:
        """Build a ServerDaemon from an UmbraConfig."""
        key_path = config.general.private_key
        try:
            local_key = KeyPair.load(key_path)
        except FileNotFoundError:
            log.info("server.generating_key", path=key_path)
            local_key = KeyPair.generate_and_save(key_path)

        # Load allowed client keys from directory
        allowed_keys = _load_allowed_keys(config.server.allowed_keys_dir)
        return cls(config, local_key, allowed_keys if allowed_keys else None)

    @property
    def stats(self) -> TunnelStats:
        # Sync live session/stream counts and byte totals from SessionManager.
        sessions = self._sessions.all()
        self._stats.active_sessions = self._sessions.count
        self._stats.active_streams = sum(s.active_streams for s in sessions)
        self._stats.bytes_sent = sum(s.bytes_sent for s in sessions)
        self._stats.bytes_received = sum(s.bytes_received for s in sessions)
        # Rebuild transport_stats to reflect accumulated bytes.
        if self._active_transport_id:
            tid = TransportId(self._active_transport_id)
            existing = self._stats.transport_stats.get(tid)
            if existing is not None:
                existing.bytes_sent = self._stats.bytes_sent
                existing.bytes_received = self._stats.bytes_received
        return self._stats

    async def close(self) -> None:
        """Cancel the running daemon task group, triggering a clean shutdown."""
        log.info("server.stopping")
        self._stats.state = TunnelState.STOPPED
        if self._cancel_scope is not None:
            self._cancel_scope.cancel()

    @property
    def public_key(self) -> bytes:
        return self._local_key.public

    @property
    def public_key_b64(self) -> str:
        return base64.b64encode(self._local_key.public).decode()

    async def run(self) -> None:
        """Start the server daemon. Blocks until cancelled."""
        configure_logging(
            level=self._config.general.log.level.value,
            fmt=self._config.general.log.format,
        )
        log.info(
            "server.starting",
            listen=self._config.server.listen,
            public_key=self._local_key.fingerprint,
        )
        self._stats.state = TunnelState.RUNNING
        self._stats.started_at = time.time()

        registry = get_registry()
        available = registry.available()
        if not available:
            raise TransportError("No transports installed. Install umbra-transport-raw.")

        # Pick the first transport that is both installed and enabled in config
        enabled_in_config = [
            name for name in available
            if name in self._config.transport
            and getattr(self._config.transport[name], "enabled", True)
        ]
        transport_name = enabled_in_config[0] if enabled_in_config else available[0]
        self._active_transport_id = transport_name
        tid = TransportId(transport_name)
        self._stats.transport_stats[tid] = TransportStats(
            transport_id=tid,
            status=TransportStatus.CONNECTED,
            connected_at=self._stats.started_at,
        )

        # Start TCP listener
        from umbra.transport.raw.tcp import TcpTransport, _TcpListenerTransport
        tcp = TcpTransport()
        listener: _TcpListenerTransport = await tcp.listen(self._config.server.listen)

        log.info("server.listening", transport=transport_name, addr=self._config.server.listen)

        async with anyio.create_task_group() as tg:
            self._cancel_scope = tg.cancel_scope
            if self._config.api.enabled:
                tg.start_soon(self._run_api)
            async with listener:
                await listener.serve(self._handle_connection)

    async def _run_api(self) -> None:
        """Start the embedded API server with a reference to this daemon."""
        import uvicorn

        from umbra.api.app import create_app

        api_app = create_app(config=self._config, daemon=self)
        host, _, port_str = self._config.api.listen.rpartition(":")
        server = uvicorn.Server(
            uvicorn.Config(
                api_app,
                host=host or "127.0.0.1",
                port=int(port_str),
                log_level="warning",
                access_log=False,
            )
        )
        log.info("api.starting", listen=self._config.api.listen)
        await server.serve()

    async def _handle_connection(self, transport: object) -> None:
        """Handle one inbound transport connection."""
        remote_addr = getattr(getattr(transport, "_stream", None), "extra", lambda *_: "unknown")("peername", "unknown")

        log.debug("server.connection_accepted", remote=str(remote_addr))

        try:
            session_conn = await self._tunnel_server.accept(transport)  # type: ignore[arg-type]
        except HandshakeError as exc:
            log.warning("server.handshake_failed", error=str(exc), remote=str(remote_addr))
            return
        except Exception as exc:
            log.error("server.accept_error", error=str(exc))
            return

        # Build session
        client_fp = KeyFingerprint(
            key_fingerprint(session_conn.client_public) if session_conn.client_public else "unknown"
        )
        session = self._sessions.create(
            client_fingerprint=client_fp,
            transport_id=TransportId("raw-tcp"),
            remote_addr=str(remote_addr),
        )
        log.info("server.session_opened", session_id=session.session_id, client=client_fp)

        try:
            async with anyio.create_task_group() as tg:
                session.cancel_scope = tg.cancel_scope
                tg.start_soon(session_conn.run)
                tg.start_soon(self._serve_session, session_conn, session.session_id)
        except Exception as exc:
            log.warning("server.session_error", session_id=session.session_id, error=str(exc))
        finally:
            self._sessions.remove(session.session_id)
            log.info("server.session_closed", session_id=session.session_id)

    async def _serve_session(
        self,
        conn: TunnelServerSession,
        session_id: object,
    ) -> None:
        """Accept and dispatch streams for one session."""
        async with anyio.create_task_group() as tg:
            while True:
                try:
                    mux_stream, destination = await conn.accept_stream()
                except Exception:
                    break

                session = self._sessions.get(session_id)  # type: ignore[arg-type]
                if session:
                    session.active_streams += 1

                handler = StreamHandler(mux_stream, destination)

                async def _run_and_decrement(
                    h: StreamHandler = handler,
                    sid: object = session_id,
                ) -> None:
                    try:
                        await h.run()
                    except Exception as exc:
                        log.debug("server.stream_error", destination=h._destination, error=str(exc))
                    finally:
                        s = self._sessions.get(sid)  # type: ignore[arg-type]
                        if s:
                            if s.active_streams > 0:
                                s.active_streams -= 1
                            s.bytes_sent += h.bytes_sent
                            s.bytes_received += h.bytes_received

                tg.start_soon(_run_and_decrement)


def _load_allowed_keys(keys_dir: str) -> set[bytes]:
    """Load all .pub key files from a directory."""
    path = Path(keys_dir)
    if not path.exists():
        return set()
    keys: set[bytes] = set()
    for pub_file in path.glob("*.pub"):
        try:
            data = pub_file.read_bytes()
            if len(data) == 32:
                keys.add(data)
            else:
                # Try base64 decode — strip optional "base64:" prefix written by dev_setup.py
                import base64 as _b64
                text = data.strip()
                if text.startswith(b"base64:"):
                    text = text[len(b"base64:"):]
                decoded = _b64.b64decode(text)
                if len(decoded) == 32:
                    keys.add(decoded)
        except Exception as exc:
            log.warning("server.bad_key_file", file=str(pub_file), error=str(exc))
    return keys


async def main() -> None:
    """Entry point for ``umbra-server`` script."""
    from umbra.common.config import load_config_or_default
    config = load_config_or_default()
    daemon = ServerDaemon.from_config(config)
    await daemon.run()
