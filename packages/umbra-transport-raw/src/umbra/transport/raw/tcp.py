"""Raw TCP transport.

Simple TCP client/server transport — useful for internal testing and as
the baseline transport when no censorship is present.

Address format:  "host:port"  (e.g., "127.0.0.1:9000")
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

import anyio
import anyio.abc

from umbra.common.config import RawTcpConfig
from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("raw-tcp")


class TcpTransport(BaseTransport):
    """Raw TCP transport.

    Implements the ``Transport`` protocol over a plain TCP connection.
    Suitable for local development, intranet, or when wrapped by a VPN.
    """

    config_model = RawTcpConfig

    def __init__(self) -> None:
        super().__init__(_TRANSPORT_ID)
        self._stream: anyio.abc.ByteStream | None = None
        self._listener: anyio.abc.Listener[anyio.abc.ByteStream] | None = None

    # ── Transport protocol ─────────────────────────────────────────────────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect to ``host:port``.

        Args:
            address: "host:port" string (e.g. "192.0.2.1:9000").
        """
        host, port_str = _parse_address(address)
        port = int(port_str)
        log.debug("tcp.connecting", host=host, port=port)
        try:
            self._stream = await anyio.connect_tcp(host, port)
        except OSError as exc:
            raise TransportError(f"TCP connect to {address!r} failed: {exc}") from exc
        self._on_connected()
        log.info("tcp.connected", host=host, port=port)

    async def accept(self, **kwargs: object) -> TcpTransport:
        """Accept one inbound TCP connection.

        The transport must have been started as a listener via ``listen()``.
        """
        if self._listener is None:
            raise TransportError("TCP transport is not listening. Call listen() first.")
        async with self._listener:
            pass  # accept is handled in listen()
        raise TransportError("accept() called outside listen() context")

    async def listen(self, address: str) -> _TcpListenerTransport:
        """Start listening on ``host:port``. Returns a listener transport."""
        host, port_str = _parse_address(address)
        port = int(port_str)
        log.info("tcp.listening", host=host, port=port)
        listener = await anyio.create_tcp_listener(local_host=host, local_port=port)
        return _TcpListenerTransport(listener)

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        assert self._stream is not None
        log.trace("tcp.send", data_len=len(data))
        try:
            await self._stream.send(data)
        except anyio.ClosedResourceError as exc:
            self._on_disconnected()
            raise TransportDisconnectedError("TCP connection closed during send") from exc
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        assert self._stream is not None
        try:
            data = await self._stream.receive(max_bytes=max_bytes)
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            self._on_disconnected()
            return b""
        self._record_received(len(data))
        log.trace("tcp.recv", data_len=len(data))
        return data

    async def close(self) -> None:
        if self._stream is not None:
            with contextlib.suppress(Exception):
                await self._stream.aclose()
            self._stream = None
        await super().close()
        log.debug("tcp.closed", transport_id=self._transport_id)


class _TcpListenerTransport:
    """Server-side TCP listener that yields accepted TcpTransport instances."""

    transport_id = TransportId("raw-tcp-listener")

    def __init__(self, listener: anyio.abc.Listener[anyio.abc.ByteStream]) -> None:
        self._listener = listener

    async def __aenter__(self) -> _TcpListenerTransport:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self._listener.aclose()

    async def accept(self) -> TcpTransport:
        """Accept one inbound connection."""
        t = TcpTransport()
        _listener_raw: Any = self._listener
        async with _listener_raw:
            stream: anyio.abc.ByteStream = await _listener_raw.accept()
        t._stream = stream
        t._on_connected()
        return t

    async def serve(self, handler: Callable[[TcpTransport], Awaitable[None]]) -> None:
        """Serve connections, calling ``handler(TcpTransport)`` for each."""

        async def _handle(stream: anyio.abc.ByteStream) -> None:
            transport = TcpTransport()
            transport._stream = stream
            transport._on_connected()
            log.trace("tcp.connection_accepted")
            await handler(transport)

        await self._listener.serve(_handle)


def _parse_address(address: str) -> tuple[str, str]:
    """Parse 'host:port' → ('host', 'port')."""
    if address.startswith("["):
        # IPv6: [::1]:9000
        bracket_end = address.index("]")
        host = address[1:bracket_end]
        rest = address[bracket_end + 1 :]
        port = rest.lstrip(":")
    elif ":" in address:
        host, port = address.rsplit(":", 1)
    else:
        raise TransportError(f"Invalid address {address!r}: expected 'host:port'")
    return host, port
