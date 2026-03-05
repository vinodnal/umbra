"""WebSocket transport.

Tunnels data over a WebSocket connection (ws:// or wss://).
Custom HTTP headers can be added for domain fronting or authentication.

Address format:  "ws://host/path" or "wss://host/path"

Optional kwargs to connect():
    headers (dict[str, str]):  Additional HTTP headers.
    subprotocol (str):         WebSocket subprotocol. Default: "umbra.v1".
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import anyio
import websockets.asyncio.client as ws_client
import websockets.exceptions

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("raw-ws")
_DEFAULT_SUBPROTOCOL = "umbra.v1"


class WebSocketTransport(BaseTransport):
    """WebSocket transport (client-side only in this implementation).

    WebSocket traffic is indistinguishable from normal browser traffic to a
    DPI firewall, especially when using wss:// with a valid SNI hostname.
    """

    def __init__(self) -> None:
        super().__init__(_TRANSPORT_ID)
        self._ws: ws_client.ClientConnection | None = None
        self._recv_buffer = bytearray()

    async def connect(
        self,
        address: str,
        *,
        headers: dict[str, str] | None = None,
        subprotocol: str = _DEFAULT_SUBPROTOCOL,
        **kwargs: object,
    ) -> None:
        """Connect to a WebSocket server.

        Args:
            address: WebSocket URL like "wss://relay.example.com/umbra".
            headers: Additional HTTP headers (e.g., {"Host": "cdn.example.com"}).
            subprotocol: WebSocket subprotocol identifier.
        """
        extra_headers = headers or {}

        log.debug("ws.connecting", url=address)
        try:
            self._ws = await ws_client.connect(
                address,
                additional_headers=extra_headers,
                subprotocols=[subprotocol] if subprotocol else None,
                open_timeout=15,
                ping_interval=30,
                ping_timeout=10,
            )
        except websockets.exceptions.WebSocketException as exc:
            raise TransportError(f"WebSocket connect to {address!r} failed: {exc}") from exc
        except OSError as exc:
            raise TransportError(f"WebSocket connect to {address!r} failed: {exc}") from exc

        self._on_connected()
        log.info("ws.connected", url=address)

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        assert self._ws is not None
        try:
            await self._ws.send(data)
        except websockets.exceptions.ConnectionClosed as exc:
            self._on_disconnected()
            raise TransportDisconnectedError("WebSocket closed during send") from exc
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        # Return buffered bytes first
        if self._recv_buffer:
            chunk = bytes(self._recv_buffer[:max_bytes])
            del self._recv_buffer[:max_bytes]
            return chunk

        self._ensure_connected()
        assert self._ws is not None
        try:
            msg = await self._ws.recv()
        except websockets.exceptions.ConnectionClosed:
            self._on_disconnected()
            return b""

        if isinstance(msg, str):
            data = msg.encode("utf-8")
        else:
            data = msg

        self._record_received(len(data))

        if len(data) <= max_bytes:
            return data

        # More data than requested — buffer the remainder
        self._recv_buffer.extend(data[max_bytes:])
        return data[:max_bytes]

    async def close(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        await super().close()
        log.debug("ws.closed")
