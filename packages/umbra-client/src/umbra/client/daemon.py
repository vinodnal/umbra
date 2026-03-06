"""Umbra client daemon — connects to server and exposes local SOCKS5/HTTP proxies.

The daemon:
  1. Loads configuration and keys.
  2. Resolves which transports to use (from config + entry points).
  3. Connects to the Umbra server via the configured transport(s).
  4. Performs the Noise IK handshake.
  5. Starts a local SOCKS5 proxy (and optional HTTP proxy) forwarding through the tunnel.
  6. Handles reconnection with exponential backoff.
"""

from __future__ import annotations

import time

import anyio

from umbra.common.config import UmbraConfig
from umbra.common.errors import HandshakeError, TransportError
from umbra.common.logging import configure_logging, get_logger
from umbra.common.types import TransportId, TunnelState, TunnelStats
from umbra.core.crypto import KeyPair
from umbra.core.registry import get_registry
from umbra.core.tunnel import TunnelClient

from .socks import Socks5Server

log = get_logger(__name__)


class ClientDaemon:
    """Umbra client daemon.

    Usage::

        daemon = ClientDaemon.from_config(cfg)
        await daemon.run()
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
        self._active_transport: object | None = None
        self._active_transport_id: str = ""
        self._cancel_scope: anyio.CancelScope | None = None

    @classmethod
    def from_config(cls, config: UmbraConfig) -> ClientDaemon:
        """Build a ClientDaemon from an UmbraConfig."""
        import base64
        key_path = config.general.private_key
        try:
            local_key = KeyPair.load(key_path)
        except FileNotFoundError:
            log.info("client.generating_key", path=key_path)
            local_key = KeyPair.generate_and_save(key_path)

        # Decode server public key from "base64:<b64>" format
        server_pk_str = config.client.server_public_key
        if server_pk_str.startswith("base64:"):
            server_pk = base64.b64decode(server_pk_str[len("base64:"):])
        else:
            server_pk = base64.b64decode(server_pk_str) if server_pk_str else b"\x00" * 32

        return cls(config, local_key, server_pk)

    @property
    def stats(self) -> TunnelStats:
        # Sync active streams from the live mux.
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
        if self._cancel_scope is not None:
            self._cancel_scope.cancel()

    async def run(self) -> None:
        """Start the daemon. Blocks until cancelled."""
        configure_logging(
            level=self._config.general.log.level.value,
            fmt=self._config.general.log.format,
        )
        log.info("client.starting", version="0.1.0")
        self._stats.state = TunnelState.STARTING
        self._stats.started_at = time.time()

        async with anyio.create_task_group() as tg:
            self._cancel_scope = tg.cancel_scope
            if self._config.api.enabled:
                tg.start_soon(self._run_api)
            tg.start_soon(self._connect_loop)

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

    async def _connect_loop(self) -> None:
        """Connection loop with exponential backoff on failure."""
        backoff = self._config.client.reconnect_base_delay
        max_backoff = self._config.client.reconnect_max_backoff

        while True:
            try:
                await self._connect_once()
                backoff = self._config.client.reconnect_base_delay   # reset on success
            except (TransportError, HandshakeError) as exc:
                log.warning("client.reconnecting", error=str(exc), backoff=backoff)
                self._stats.state = TunnelState.RECONNECTING
                await anyio.sleep(backoff)
                backoff = min(max_backoff, backoff * 2)
            except Exception as exc:
                log.error("client.fatal_error", error=str(exc))
                self._stats.state = TunnelState.FAILED
                raise

    async def _connect_once(self) -> None:
        """Connect to server, start proxy, run until disconnected."""
        # Pick transport — only use transports that are both installed and enabled in config
        registry = get_registry()
        available = registry.available()

        if not available:
            raise TransportError("No transports installed. Install umbra-transport-raw.")

        # Filter to transports that have a config entry and are enabled
        enabled_in_config = [
            name for name in available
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
        log.info("client.using_transport", transport=transport_name)
        transport = registry.create(transport_name)
        self._active_transport_id = transport_name
        self._active_transport = transport

        # Connect transport
        server_addr = self._pick_server_address(transport_name)
        await transport.connect(server_addr)

        # Noise handshake + mux
        self._tunnel = TunnelClient(self._local_key, self._server_public)
        await self._tunnel.connect(transport)
        self._stats.state = TunnelState.RUNNING

        log.info("client.connected", transport=transport_name, server=server_addr)

        # Start proxy servers, mux read loop, and keepalive.
        # _run_mux cancels the scope when the tunnel drops so _serve_socks5
        # and _keepalive are torn down immediately instead of hanging forever.
        async with anyio.create_task_group() as tg:
            tg.start_soon(self._run_mux, tg.cancel_scope)
            tg.start_soon(self._serve_socks5)
            tg.start_soon(self._keepalive)

    async def _run_mux(self, cancel_scope: anyio.CancelScope) -> None:
        """Drive the mux receive loop; cancel the task group when the tunnel drops."""
        try:
            assert self._tunnel is not None
            await self._tunnel.run()
        finally:
            log.info("client.disconnected")
            self._stats.state = TunnelState.RECONNECTING
            cancel_scope.cancel()

    async def _serve_socks5(self) -> None:
        """Run the SOCKS5 proxy until cancelled."""
        assert self._tunnel is not None
        listen = self._config.client.socks_listen

        async def connect_fn(destination: str) -> object:
            assert self._tunnel is not None
            return await self._tunnel.open_stream(destination)

        server = Socks5Server(listen, connect_fn)
        await server.serve()

    async def _keepalive(self) -> None:
        """Send keepalive pings every 30 seconds."""
        while True:
            await anyio.sleep(30)
            if self._tunnel:
                try:
                    await self._tunnel.ping()
                except Exception:
                    break

    def _pick_server_address(self, transport_name: str) -> str:
        """Pick a server address from transport config."""
        tcfg = self._config.transport.get(transport_name)
        if tcfg and hasattr(tcfg, "address") and tcfg.address:
            return tcfg.address  # type: ignore[union-attr]
        return self._config.server.listen


async def main() -> None:
    """Entry point for ``umbra-client`` script."""
    from umbra.common.config import load_config_or_default
    config = load_config_or_default()
    daemon = ClientDaemon.from_config(config)
    await daemon.run()
