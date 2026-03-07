"""Umbra client daemon — connects to server and exposes local SOCKS5/HTTP proxies.

The daemon lifecycle
--------------------
1. Load configuration and keys.
2. Resolve which transports to use (from config + entry points).
3. Connect to the Umbra server via the configured transport(s).
4. Perform the Noise IK handshake.
5. Start a local SOCKS5 proxy (and optional HTTP proxy) forwarding through the
   tunnel.
6. Reconnect with exponential back-off + jitter on any failure.

Resilience features
-------------------
* **Exponential back-off with jitter** — avoids thundering-herd reconnects when
  a server restarts and multiple clients all reconnect simultaneously.
* **Broad exception catching** — unexpected errors trigger a reconnect instead
  of crashing the daemon.
* **Clean transport teardown** — the old tunnel and transport are explicitly
  closed before starting a fresh connection attempt.
* **Keepalive** — ping failures immediately cancel the current connection scope
  so the outer reconnect loop wakes up promptly.
* **HTTP CONNECT proxy** — started alongside SOCKS5 when configured.
"""

from __future__ import annotations

import contextlib
import random
import time
from typing import TYPE_CHECKING, Any

import anyio

from umbra.common.errors import HandshakeError, ProtocolError, TransportError
from umbra.common.logging import configure_logging, get_logger
from umbra.common.types import TransportId, TunnelState, TunnelStats
from umbra.common.version import get_version
from umbra.core.crypto import KeyPair
from umbra.core.registry import get_registry
from umbra.core.tunnel import TunnelClient

from .http_proxy import HttpConnectProxy
from .socks import Socks5Server

if TYPE_CHECKING:
    from umbra.common.config import UmbraConfig

log = get_logger(__name__)


class ClientDaemon:
    """Umbra client daemon.

    Usage::

        daemon = ClientDaemon.from_config(cfg)
        await daemon.run()  # blocks until cancelled / close() is called
    """

    def __init__(
        self,
        config: UmbraConfig,
        local_key: KeyPair,
        server_public_key: bytes,
    ) -> None:
        self._config = config
        self._local_key = local_key
        self._server_public = server_public_key
        self._tunnel: TunnelClient | None = None
        self._stats = TunnelStats(state=TunnelState.STOPPED)
        self._active_transport: Any = None
        self._active_transport_id: str = ""
        self._cancel_scope: anyio.CancelScope | None = None
        self._connection_scope: anyio.CancelScope | None = None
        self._reconnect_attempts: int = 0
        self._api_server: object | None = None  # uvicorn.Server, kept for graceful stop
        self._should_restart: bool = False

    @classmethod
    def from_config(cls, config: UmbraConfig) -> ClientDaemon:
        """Build a ClientDaemon from an UmbraConfig."""
        import base64

        key_path = config.general.private_key
        try:
            local_key = KeyPair.load(key_path)
            log.info("client.loaded_key", path=key_path)
        except FileNotFoundError:
            log.info("client.generating_key", path=key_path)
            local_key = KeyPair.generate_and_save(key_path)

        # Decode server public key from "base64:<b64>" format
        server_pk_str = config.client.server_public_key
        if server_pk_str.startswith("base64:"):
            server_pk = base64.b64decode(server_pk_str[len("base64:") :])
        else:
            server_pk = base64.b64decode(server_pk_str) if server_pk_str else b"\x00" * 32

        return cls(config, local_key, server_pk)

    @property
    def public_key(self) -> bytes:
        """This client's Noise IK X25519 public key."""
        return self._local_key.public

    @property
    def public_key_b64(self) -> str:
        import base64

        return base64.b64encode(self._local_key.public).decode()

    @property
    def trusted_keys(self) -> list[str]:
        """Human-readable description of the trusted server key for the keys page."""
        from umbra.common.utils import key_fingerprint

        if self._server_public and any(self._server_public):
            fp = key_fingerprint(self._server_public)
            return [f"server ({fp[:16]}…)"]
        return []

    @property
    def stats(self) -> TunnelStats:
        if self._tunnel is not None and self._tunnel._mux is not None:
            self._stats.active_streams = len(self._tunnel._mux._streams)
        # Sync bytes and transport_stats from the active transport.
        if self._active_transport is not None and hasattr(self._active_transport, "stats"):
            ts = self._active_transport.stats
            tid = TransportId(self._active_transport_id)
            self._stats.transport_stats = {tid: ts}
            self._stats.bytes_sent = ts.bytes_sent
            self._stats.bytes_received = ts.bytes_received
        return self._stats

    async def close(self) -> None:
        """Cancel the running daemon task group, triggering a clean shutdown."""
        log.info("client.stopping")
        self._stats.state = TunnelState.STOPPED
        # Signal uvicorn to exit gracefully *before* cancelling the scope.
        if self._api_server is not None:
            _s: object = self._api_server
            if hasattr(_s, "should_exit"):
                _s.should_exit = True
        if self._cancel_scope is not None:
            self._cancel_scope.cancel()

    async def restart(self) -> None:
        """Signal the daemon to stop and restart (sets flag, then closes)."""
        log.info("client.restart_requested")
        self._should_restart = True
        await self.close()

    async def reconnect_transport(self, transport_name: str) -> None:
        """Drop the active connection so the reconnect loop reconnects immediately.

        Cancels the inner connection scope for the current ``_connect_once`` run
        without stopping the daemon.  The ``_connect_loop`` will immediately pick
        a fresh connection using the highest-priority enabled transport.
        """
        log.info("client.reconnect_requested", transport=transport_name)
        if self._connection_scope is not None:
            self._connection_scope.cancel()

    async def run(self) -> None:
        """Start the daemon. Blocks until cancelled."""
        configure_logging(
            level=self._config.general.log.level.value,
            fmt=self._config.general.log.format,
            file=self._config.general.log.file,
        )
        log.info("client.starting", version=get_version())
        self._stats.state = TunnelState.STARTING
        self._stats.started_at = time.time()

        async with anyio.create_task_group() as tg:
            self._cancel_scope = tg.cancel_scope
            tg.start_soon(self._handle_signals)
            if self._config.api.enabled:
                tg.start_soon(self._run_api_safe)
            tg.start_soon(self._connect_loop)

    async def _handle_signals(self) -> None:
        """POSIX only: cancel the daemon on SIGTERM so teardown is graceful."""
        import sys

        if sys.platform == "win32":
            return
        import signal as _signal

        with anyio.open_signal_receiver(_signal.SIGTERM) as sigiter:
            async for _ in sigiter:
                log.info("client.sigterm")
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
        except Exception as exc:
            log.error("api.crashed", error=str(exc), exc_info=True)
            log.warning("api.disabled", reason="see api.crashed log entry above")

    async def _run_api_safe(self) -> None:
        """Wrapper around ``_run_api`` that catches errors without crashing the daemon.

        An API failure is non-fatal — the tunnel continues to serve clients
        even if the management API goes down.
        """
        try:
            await self._run_api()
        except Exception as exc:
            log.error("api.crashed", error=str(exc), exc_info=True)
            log.warning("api.disabled", reason="see api.crashed log entry above")

    async def _connect_loop(self) -> None:
        """Connection loop with exponential back-off and jitter on failure.

        The loop never exits on its own — it runs until the parent task group
        is cancelled (e.g. when ``close()`` is called).

        Back-off strategy
        -----------------
        On each failure the delay is doubled (capped at ``reconnect_max_backoff``)
        then multiplied by a random factor in [0.75, 1.25] to spread reconnects
        across time when many clients restart simultaneously.
        """
        backoff = self._config.client.reconnect_base_delay
        max_backoff = self._config.client.reconnect_max_backoff

        while True:
            try:
                await self._connect_once()
                # Successful connection terminated gracefully — reset back-off.
                log.debug(
                    "client.backoff_reset",
                    next_backoff=self._config.client.reconnect_base_delay,
                )
                backoff = self._config.client.reconnect_base_delay
            except (TransportError, HandshakeError, OSError) as exc:
                log.warning("client.reconnecting", error=str(exc), backoff=round(backoff, 2))
                self._stats.state = TunnelState.RECONNECTING
                self._reconnect_attempts += 1
                await anyio.sleep(backoff)
                # Exponential growth with ±25 % jitter.
                backoff = min(max_backoff, backoff * 2) * (0.75 + 0.5 * random.random())  # noqa: S311
            except BaseExceptionGroup as exc_group:
                # anyio wraps task-group errors in ExceptionGroup — unwrap and
                # re-raise if they are all expected reconnect errors; otherwise
                # treat as unexpected.
                flat = list(exc_group.exceptions)
                if all(isinstance(e, TransportError | HandshakeError | OSError) for e in flat):
                    first = flat[0]
                    log.warning("client.reconnecting", error=str(first), backoff=round(backoff, 2))
                else:
                    log.error("client.unexpected_error", error=str(exc_group), exc_info=True)
                self._stats.state = TunnelState.RECONNECTING
                self._reconnect_attempts += 1
                await anyio.sleep(backoff)
                backoff = min(max_backoff, backoff * 2) * (0.75 + 0.5 * random.random())  # noqa: S311
            except Exception as exc:
                # Unexpected error — log and reconnect rather than crashing.
                log.error("client.unexpected_error", error=str(exc), exc_info=True)
                self._stats.state = TunnelState.RECONNECTING
                self._reconnect_attempts += 1
                await anyio.sleep(backoff)
                backoff = min(max_backoff, backoff * 2) * (0.75 + 0.5 * random.random())  # noqa: S311

    async def _connect_once(self) -> None:
        """Connect to server, start proxies, run until disconnected.

        This method is responsible for the full lifecycle of one connection
        attempt.  It always cleans up the transport/tunnel before returning,
        even on error, so the reconnect loop starts fresh each time.
        """
        # ── Pick transport ───────────────────────────────────────────────────────────
        registry = get_registry()
        available = registry.available()

        if not available:
            raise TransportError("No transports installed. Install umbra-transport-raw.")

        # Filter to transports that have a config entry and are enabled.
        enabled_in_config = [
            name
            for name in available
            if name in self._config.transport
            and getattr(self._config.transport[name], "enabled", True)
        ]
        if not enabled_in_config:
            raise TransportError(
                f"No configured+enabled transport found. "
                f"Installed: {available}. "
                f"Add a matching [transport.<name>] section with enabled=true to your config."
            )

        transport_name = enabled_in_config[0]
        log.trace(
            "client.transport_candidates",
            available=available,
            enabled=enabled_in_config,
            selected=transport_name,
        )
        log.info("client.using_transport", transport=transport_name)
        transport = registry.create(transport_name)
        self._active_transport_id = transport_name
        self._active_transport = transport

        # ── Connect transport + Noise handshake ──────────────────────────────────
        server_addr = self._pick_server_address(transport_name)
        try:
            await transport.connect(server_addr)
        except Exception:
            # Reset references before propagating so the loop doesn't hold
            # a stale transport.
            self._active_transport = None
            raise

        tunnel = TunnelClient(self._local_key, self._server_public)
        try:
            await tunnel.connect(transport)
        except Exception:
            await _close_silent(transport)
            self._active_transport = None
            raise

        self._tunnel = tunnel
        self._stats.state = TunnelState.RUNNING
        log.info("client.connected", transport=transport_name, server=server_addr)

        # ── Run proxy servers + mux loop + keepalive ─────────────────────────────
        # ``_run_mux`` cancels the scope when the tunnel drops, which tears
        # down the proxy servers and keepalive promptly instead of letting them
        # hang forever on a dead connection.
        try:
            async with anyio.create_task_group() as tg:
                self._connection_scope = tg.cancel_scope
                tg.start_soon(self._run_mux, tg.cancel_scope)
                tg.start_soon(self._serve_socks5)
                if self._config.client.http_listen:
                    tg.start_soon(self._serve_http)
                tg.start_soon(self._keepalive, tg.cancel_scope)
        finally:
            self._connection_scope = None
            self._tunnel = None
            await _close_silent(transport)
            self._active_transport = None
            self._active_transport_id = ""

    async def _run_mux(self, cancel_scope: anyio.CancelScope) -> None:
        """Drive the mux receive loop.

        When the tunnel drops (EOF, decryption error, or any other exception)
        we cancel the task group so the proxy servers and keepalive are torn
        down immediately rather than hanging on a dead connection.
        """
        if self._tunnel is None:
            raise ProtocolError("_run_mux called before tunnel is connected")
        try:
            await self._tunnel.run()
        except Exception as exc:
            log.debug("client.mux_ended", error=str(exc))
        finally:
            log.info("client.disconnected")
            self._stats.state = TunnelState.RECONNECTING
            cancel_scope.cancel()

    async def _serve_socks5(self) -> None:
        """Run the SOCKS5 proxy until cancelled."""
        if self._tunnel is None:
            raise ProtocolError("_serve_socks5 called before tunnel is connected")
        listen = self._config.client.socks_listen
        log.trace("client.socks5_starting", listen=listen)

        async def connect_fn(destination: str) -> object:
            if self._tunnel is None:
                raise ProtocolError("Tunnel is not connected")
            return await self._tunnel.open_stream(destination)

        server = Socks5Server(listen, connect_fn)
        await server.serve()

    async def _serve_http(self) -> None:
        """Run the HTTP CONNECT proxy until cancelled, if configured."""
        if self._tunnel is None:
            raise ProtocolError("_serve_http called before tunnel is connected")
        listen = self._config.client.http_listen
        if not listen:
            return
        log.trace("client.http_proxy_starting", listen=listen)

        async def connect_fn(destination: str) -> object:
            if self._tunnel is None:
                raise ProtocolError("Tunnel is not connected")
            return await self._tunnel.open_stream(destination)

        proxy = HttpConnectProxy(listen, connect_fn)
        await proxy.serve()

    async def _keepalive(self, cancel_scope: anyio.CancelScope) -> None:
        """Send mux-level PING keepalives every 30 seconds.

        If a ping fails the connection is considered dead.  We cancel the task
        group scope so that ``_run_mux``, ``_serve_socks5``, and ``_serve_http``
        are torn down and the reconnect loop takes over.
        """
        while True:
            await anyio.sleep(30)
            if self._tunnel is None:
                break
            log.trace("client.keepalive_ping")
            try:
                await self._tunnel.ping()
            except Exception as exc:
                log.warning("client.keepalive_failed", error=str(exc))
                cancel_scope.cancel()
                break

    def _pick_server_address(self, transport_name: str) -> str:
        """Pick a server address from transport config.

        Prefers the explicit ``address`` field in the transport's config block.
        Falls back to ``server.listen`` from the general config.
        """
        tcfg = self._config.transport.get(transport_name)
        if tcfg and hasattr(tcfg, "address") and getattr(tcfg, "address", None):
            addr = str(getattr(tcfg, "address", None))
            log.trace(
                "client.server_address",
                source="transport_config",
                address=addr,
                transport=transport_name,
            )
            return addr
        addr = self._config.server.listen
        log.trace(
            "client.server_address",
            source="server_listen",
            address=addr,
            transport=transport_name,
        )
        return addr


async def _close_silent(obj: object) -> None:
    """Close *obj* without raising — tolerates objects without a close method."""
    close = getattr(obj, "aclose", None) or getattr(obj, "close", None)
    if close is None:
        return
    with contextlib.suppress(Exception):
        result = close()
        if hasattr(result, "__await__"):
            await result


async def main() -> None:
    """Entry point for ``umbra-client`` script."""
    from umbra.common.config import load_config_or_default

    config = load_config_or_default()
    daemon = ClientDaemon.from_config(config)
    await daemon.run()
