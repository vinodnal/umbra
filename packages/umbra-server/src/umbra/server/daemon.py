"""Umbra server daemon — accepts tunnel connections and relays to destinations.

Flow for each client connection
-------------------------------
1. ``Transport.accept()`` → raw TCP stream from a client.
2. ``AccessControl.admit()`` → reject unknown keys and rate-limited clients fast,
   *before* the expensive Noise handshake.
3. Noise IK handshake (with a wall-clock timeout) → verify the client key and
   establish an encrypted, authenticated channel.
4. ``SessionManager.create()`` → register the session.
5. ``Multiplexer.accept_stream()`` loop → each accepted stream carries one
   TCP-CONNECT request.  ``StreamHandler.run()`` relays to the destination.

Resilience features
-------------------
* **Handshake timeout** — stalled connections are dropped after
  ``_HANDSHAKE_TIMEOUT`` seconds so they cannot block the listener.
* **AccessControl** — key allowlist + per-client rate limiting + global cap.
* **Isolated API task** — API server exceptions are caught and logged; they do
  not crash the whole daemon.
* **Idle-session eviction** — a background task cancels sessions that have had
  no stream activity for ``_IDLE_SESSION_TIMEOUT`` seconds.
* **Graceful shutdown** — ``close()`` cancels the root scope, which tears down
  all child tasks and session task groups.
"""

from __future__ import annotations

import base64
import contextlib
from pathlib import Path
import time
from typing import TYPE_CHECKING

import anyio

from umbra.common.errors import AuthError, HandshakeError, ProtocolError, TransportError
from umbra.common.logging import configure_logging, get_logger
from umbra.common.types import (
    KeyFingerprint,
    TransportId,
    TransportStats,
    TransportStatus,
    TunnelState,
    TunnelStats,
)
from umbra.common.utils import key_fingerprint
from umbra.core.crypto import KeyPair
from umbra.core.registry import get_registry
from umbra.core.tunnel import TunnelServer, TunnelServerSession

from .access import AccessControl
from .session import SessionManager
from .stream_handler import StreamHandler

if TYPE_CHECKING:
    from umbra.common.config import UmbraConfig

log = get_logger(__name__)

# Seconds to wait for a Noise IK handshake to complete before dropping the connection.
_HANDSHAKE_TIMEOUT: float = 15.0

# Seconds an idle session (no open streams) may live before being evicted.
_IDLE_SESSION_TIMEOUT: float = 300.0

# How frequently the eviction loop runs (seconds).
_EVICTION_INTERVAL: float = 60.0


class ServerDaemon:
    """Umbra server daemon.

    Listens on a transport and serves tunnel connections from authenticated
    clients.

    Usage::

        daemon = ServerDaemon.from_config(cfg)
        await daemon.run()  # blocks until cancelled / close() is called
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
        self._access = AccessControl(
            allowed_keys_dir=config.server.allowed_keys_dir if allowed_keys is None else None,
            max_sessions=config.server.max_sessions,
        )
        self._stats = TunnelStats(state=TunnelState.STOPPED)
        self._tunnel_server = TunnelServer(local_key, allowed_keys)
        self._active_transport_id: str = ""
        self._cancel_scope: anyio.CancelScope | None = None
        self._api_server: object | None = None  # uvicorn.Server, kept for graceful stop
        self._should_restart: bool = False

    @classmethod
    def from_config(cls, config: UmbraConfig) -> ServerDaemon:
        """Build a ServerDaemon from an UmbraConfig."""
        key_path = config.general.private_key
        try:
            local_key = KeyPair.load(key_path)
            log.info("server.loaded_key", path=key_path)
        except FileNotFoundError:
            log.info("server.generating_key", path=key_path)
            local_key = KeyPair.generate_and_save(key_path)

        # Load allowed client keys from directory
        allowed_keys = _load_allowed_keys(config.server.allowed_keys_dir)
        log.info(
            "server.allowed_keys_loaded",
            directory=config.server.allowed_keys_dir,
            count=len(allowed_keys),
        )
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
        # Signal uvicorn to exit gracefully *before* cancelling the scope so
        # its lifespan handler shuts down cleanly instead of raising CancelledError.
        if self._api_server is not None:
            _s: object = self._api_server
            if hasattr(_s, "should_exit"):
                _s.should_exit = True
        if self._cancel_scope is not None:
            self._cancel_scope.cancel()

    async def restart(self) -> None:
        """Signal the daemon to stop and restart (sets flag, then closes)."""
        log.info("server.restart_requested")
        self._should_restart = True
        await self.close()

    @property
    def public_key(self) -> bytes:
        return self._local_key.public

    @property
    def public_key_b64(self) -> str:
        return base64.b64encode(self._local_key.public).decode()

    async def run(self) -> None:
        """Start the server daemon. Blocks until cancelled or ``close()`` is called."""
        configure_logging(
            level=self._config.general.log.level.value,
            fmt=self._config.general.log.format,
            file=self._config.general.log.file,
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

        # Pick the first transport that is both installed and enabled in config.
        enabled_in_config = [
            name
            for name in available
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

        # Start TCP listener.
        from umbra.transport.raw.tcp import TcpTransport, _TcpListenerTransport

        tcp = TcpTransport()
        listener: _TcpListenerTransport = await tcp.listen(self._config.server.listen)

        log.info("server.listening", transport=transport_name, addr=self._config.server.listen)

        async with anyio.create_task_group() as tg:
            self._cancel_scope = tg.cancel_scope
            tg.start_soon(self._handle_signals)
            if self._config.api.enabled:
                tg.start_soon(self._run_api_safe)
            tg.start_soon(self._eviction_loop)
            async with listener:
                await listener.serve(self._handle_connection)

    async def _handle_signals(self) -> None:
        """POSIX only: cancel the daemon on SIGTERM so teardown is graceful."""
        import sys

        if sys.platform == "win32":
            return
        import signal as _signal

        with anyio.open_signal_receiver(_signal.SIGTERM) as sigiter:
            async for _ in sigiter:
                log.info("server.sigterm")
                await self.close()
                return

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
        self._api_server = server
        log.info("api.starting", listen=self._config.api.listen)
        try:
            await server.serve()
        finally:
            self._api_server = None

    async def _run_api_safe(self) -> None:
        """Wrapper around ``_run_api`` that catches errors without crashing the daemon.

        Runs uvicorn inside a shielded anyio CancelScope so that
        ``_cancel_scope.cancel()`` in ``close()`` cannot inject a
        CancelledError into uvicorn lifespan receive() queue mid-shutdown.
        Uvicorn is stopped cleanly via ``server.should_exit = True``; the shield
        just prevents the race between the two shutdown signals.
        """
        try:
            with anyio.CancelScope(shield=True):
                await self._run_api()
        except (OSError, RuntimeError) as exc:  # API server failed to bind or crashed unexpectedly
            log.error("api.crashed", error=str(exc), exc_info=True)
            log.warning("api.disabled", reason="see api.crashed log entry above")

    async def _eviction_loop(self) -> None:
        """Periodically evict sessions that have been idle too long.

        Runs every ``_EVICTION_INTERVAL`` seconds and cancels sessions whose
        ``idle_time`` exceeds ``_IDLE_SESSION_TIMEOUT``.
        """
        while True:
            await anyio.sleep(_EVICTION_INTERVAL)
            log.trace("server.eviction_check", active_sessions=self._sessions.count)
            evicted = self._sessions.evict_idle(_IDLE_SESSION_TIMEOUT)
            if evicted:
                log.info(
                    "server.sessions_evicted",
                    count=len(evicted),
                    session_ids=[str(s) for s in evicted],
                )

    async def _handle_connection(self, transport: object) -> None:
        """Handle one inbound transport connection.

        Steps:
        1. Extract the remote peer address for logging.
        2. Perform the Noise IK handshake under a hard timeout.
        3. Check access control (key allowlist + rate limit).
        4. Register a new session and dispatch streams.
        """
        remote_addr = _get_remote_addr(transport)
        log.debug("server.connection_accepted", remote=remote_addr)

        # ── Noise IK handshake with timeout ────────────────────────────────────────────
        log.trace("server.handshake_starting", remote=remote_addr, timeout=_HANDSHAKE_TIMEOUT)
        try:
            with anyio.fail_after(_HANDSHAKE_TIMEOUT):
                session_conn = await self._tunnel_server.accept(transport)  # type: ignore[arg-type]
        except TimeoutError:
            log.warning(
                "server.handshake_timeout",
                remote=remote_addr,
                timeout=_HANDSHAKE_TIMEOUT,
            )
            return
        except HandshakeError as exc:
            log.warning("server.handshake_failed", error=str(exc), remote=remote_addr)
            return
        except (TransportError, OSError) as exc:  # unexpected transport or I/O error during accept
            log.error("server.accept_error", error=str(exc), remote=remote_addr, exc_info=True)
            return

        # ── Access control ────────────────────────────────────────────────────
        client_pub = session_conn.client_public
        log.trace("server.access_check", remote=remote_addr, has_key=client_pub is not None)
        if client_pub:
            try:
                self._access.admit(client_pub)
            except AuthError as exc:
                log.warning("server.access_denied", reason=str(exc), remote=remote_addr)
                return

        # ── Build session ────────────────────────────────────────────────────────
        client_fp = KeyFingerprint(key_fingerprint(client_pub) if client_pub else "unknown")
        try:
            session = self._sessions.create(
                client_fingerprint=client_fp,
                transport_id=TransportId("raw-tcp"),
                remote_addr=remote_addr,
            )
        except AuthError as exc:
            log.warning("server.session_rejected", reason=str(exc), remote=remote_addr)
            return

        if client_pub:
            self._access.on_session_opened(client_pub)

        log.info("server.session_opened", session_id=session.session_id, client=client_fp)

        try:
            async with anyio.create_task_group() as tg:
                session.cancel_scope = tg.cancel_scope
                tg.start_soon(session_conn.run)
                tg.start_soon(self._serve_session, session_conn, session.session_id)
        except (TransportError, ProtocolError, OSError) as exc:  # session-level error
            log.warning("server.session_error", session_id=session.session_id, error=str(exc))
            self._sessions.remove(session.session_id)
            if client_pub:
                self._access.on_session_closed(client_pub)
            log.info("server.session_closed", session_id=session.session_id)

    async def _serve_session(
        self,
        conn: TunnelServerSession,
        session_id: object,
    ) -> None:
        """Accept and dispatch streams for one authenticated session.

        Each accepted mux stream is handed to a ``StreamHandler`` in its own
        task.  Stream errors are isolated: a broken stream does not affect other
        streams in the same session.
        """
        async with anyio.create_task_group() as tg:
            while True:
                try:
                    mux_stream, destination = await conn.accept_stream()
                except (TransportError, ProtocolError, EOFError, OSError) as exc:
                    log.debug(
                        "server.accept_stream_ended",
                        session_id=str(session_id),
                        error=str(exc),
                    )
                    break

                log.trace(
                    "server.stream_dispatched",
                    session_id=str(session_id),
                    destination=destination,
                )
                session = self._sessions.get(session_id)  # type: ignore[arg-type]
                if session:
                    session.active_streams += 1

                handler = StreamHandler(
                    mux_stream,
                    destination,
                    on_activity=(session.touch if session else None),
                )

                async def _run_and_decrement(
                    h: StreamHandler = handler,
                    sid: object = session_id,
                ) -> None:
                    try:
                        await h.run()
                    except (TransportError, ProtocolError, OSError, EOFError) as exc:
                        log.debug(
                            "server.stream_error",
                            destination=h._destination,
                            error=str(exc),
                        )
                    finally:
                        s = self._sessions.get(sid)  # type: ignore[arg-type]
                        if s:
                            s.active_streams = max(0, s.active_streams - 1)
                            s.bytes_sent += h.bytes_sent
                            s.bytes_received += h.bytes_received

                tg.start_soon(_run_and_decrement)


def _load_allowed_keys(keys_dir: str) -> set[bytes]:
    """Load all ``.pub`` key files from *keys_dir* and return raw 32-byte keys.

    Accepted formats:
    * 32 raw bytes.
    * Base64-encoded 32 bytes (with or without the ``base64:`` prefix written
      by ``umbra dev setup``).

    Invalid or unreadable files are skipped with a warning.
    """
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
                # Try base64 decode — strip optional "base64:" prefix written by umbra dev setup
                import base64 as _b64

                text = data.strip()
                if text.startswith(b"base64:"):
                    text = text[len(b"base64:") :]
                decoded = _b64.b64decode(text)
                if len(decoded) == 32:
                    keys.add(decoded)
                else:
                    log.warning(
                        "server.bad_key_file",
                        file=str(pub_file),
                        error=f"decoded to {len(decoded)} bytes, expected 32",
                    )
        except (OSError, ValueError) as exc:  # unreadable file or invalid key encoding
            log.warning("server.bad_key_file", file=str(pub_file), error=str(exc))
    return keys


def _get_remote_addr(transport: object) -> str:
    """Best-effort extraction of the peer address from a transport object.

    Different transport implementations store the peer address in different
    places.  We try a few common locations and fall back to ``"unknown"``.
    """
    # anyio TcpStream-backed transports
    for attr in ("_stream", "_socket", "socket"):
        inner = getattr(transport, attr, None)
        if inner is None:
            continue
        extra_fn = getattr(inner, "extra", None)
        if callable(extra_fn):
            with contextlib.suppress(Exception):
                peer = extra_fn("peername")
                if peer:
                    return f"{peer[0]}:{peer[1]}" if isinstance(peer, list | tuple) else str(peer)
    # Direct extra() method on the transport itself
    extra_fn = getattr(transport, "extra", None)
    if callable(extra_fn):
        with contextlib.suppress(Exception):
            peer = extra_fn("peername")
            if peer:
                return f"{peer[0]}:{peer[1]}" if isinstance(peer, list | tuple) else str(peer)
    return "unknown"


async def main() -> None:
    """Entry point for ``umbra-server`` script."""
    from umbra.common.config import load_config_or_default

    config = load_config_or_default()
    daemon = ServerDaemon.from_config(config)
    await daemon.run()
