"""HTTP CONNECT proxy server.

Accepts HTTP CONNECT requests from browsers / ``curl --proxy`` / apps and
forwards the resulting TCP stream through the Umbra tunnel.

Only HTTP CONNECT (tunneling) is supported.  Plain HTTP GET/POST is not
proxied — this proxy is designed solely for HTTPS / arbitrary TCP tunneling.

RFC 7231 §4.3.6 — CONNECT method.
"""

from __future__ import annotations

import contextlib
import re
from typing import TYPE_CHECKING, Any

import anyio
import anyio.abc

from umbra.common.errors import TransportError
from umbra.common.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

log = get_logger(__name__)

_CONNECT_RE = re.compile(
    rb"^CONNECT\s+(?P<host>[^\s:]+):(?P<port>\d+)\s+HTTP/1\.[01]\r\n",
    re.IGNORECASE,
)
_HEADER_END = b"\r\n\r\n"

_HTTP_200 = b"HTTP/1.1 200 Connection Established\r\nProxy-Agent: Umbra/1\r\n\r\n"
_HTTP_400 = b"HTTP/1.1 400 Bad Request\r\n\r\n"
_HTTP_503 = b"HTTP/1.1 503 Service Unavailable\r\n\r\n"

_MAX_HEADER_BYTES = 8192


def _split_addr(addr: str) -> tuple[str, int]:
    host, _, port_str = addr.rpartition(":")
    return host or "127.0.0.1", int(port_str)


class HttpConnectProxy:
    """HTTP CONNECT proxy server.

    For each CONNECT request the proxy calls ``connect_fn(destination)``
    where *destination* is ``"host:port"``.  The coroutine should return an
    object with async ``send(bytes)`` and ``recv(int) -> bytes`` methods
    (i.e. a ``TunnelStream`` from umbra-core).

    Usage::

        proxy = HttpConnectProxy(
            listen_addr="127.0.0.1:8080",
            connect_fn=lambda dest: tunnel_client.open_stream(dest),
        )
        await proxy.serve()
    """

    def __init__(
        self,
        listen_addr: str,
        connect_fn: Callable[[str], Awaitable[Any]],
    ) -> None:
        self._listen_addr = listen_addr
        self._connect_fn = connect_fn

    async def serve(self) -> None:
        """Start accepting HTTP CONNECT connections (runs until cancelled)."""
        host, port = _split_addr(self._listen_addr)
        log.info("http_proxy.listening", host=host, port=port)

        async def _handler(stream: anyio.abc.ByteStream) -> None:
            try:
                await self._handle(stream)
            except (OSError, TransportError) as exc:  # connection error; stream closed in finally
                log.debug("http_proxy.connection_error", error=str(exc))
                await stream.aclose()

        listener = await anyio.create_tcp_listener(
            local_host=host,
            local_port=port,
        )
        async with listener:
            await listener.serve(_handler)

    # ──────────────────────────────── request handling ────────────────────────

    async def _handle(self, client: anyio.abc.ByteStream) -> None:
        """Parse one CONNECT request and set up the relay."""
        headers_raw = await self._read_headers(client)
        if headers_raw is None:
            log.warning("http_proxy.request_timeout")
            await client.send(b"HTTP/1.1 408 Request Timeout\r\n\r\n")
            return

        m = _CONNECT_RE.match(headers_raw)
        if not m:
            log.warning("http_proxy.bad_request")
            await client.send(_HTTP_400)
            return

        host = m.group("host").decode("ascii", errors="replace")
        port = int(m.group("port"))
        destination = f"{host}:{port}"

        log.info("http_proxy.connect", destination=destination)

        try:
            stream = await self._connect_fn(destination)
        except (TransportError, OSError) as exc:  # tunnel connection refused or network error
            log.warning("http_proxy.tunnel_error", destination=destination, error=str(exc))
            await client.send(_HTTP_503)
            return

        await client.send(_HTTP_200)
        log.info("http_proxy.relaying", destination=destination)

        # Bidirectional relay
        with contextlib.suppress(Exception):
            async with anyio.create_task_group() as tg:
                tg.start_soon(_relay, client, stream, "client→tunnel")
                tg.start_soon(_relay_back, stream, client, "tunnel→client")
        log.debug("http_proxy.relay_ended", destination=destination)

    async def _read_headers(self, stream: anyio.abc.ByteStream) -> bytes | None:
        """Read until ``\\r\\n\\r\\n`` or max header size exceeded."""
        buf = b""
        while len(buf) < _MAX_HEADER_BYTES:
            chunk = await stream.receive(1024)
            if not chunk:
                return None
            buf += chunk
            log.trace("http_proxy.header_buf", size=len(buf))
            if _HEADER_END in buf:
                return buf
        return None


# ─────────────────────────────────── relay helpers ────────────────────────────


async def _relay(src: anyio.abc.ByteStream, dst: object, label: str) -> None:
    """Copy bytes from anyio *src* stream to tunnel *dst*."""
    with contextlib.suppress(Exception):
        while True:
            data = await src.receive(65536)
            if not data:
                break
            log.trace("http_proxy.relay", direction=label, data_len=len(data))
            await dst.send(data)  # type: ignore[attr-defined]


async def _relay_back(src: object, dst: anyio.abc.ByteStream, label: str) -> None:
    """Copy bytes from tunnel *src* back to anyio *dst* stream."""
    with contextlib.suppress(Exception):
        while True:
            data = await src.recv(65536)  # type: ignore[attr-defined]
            if not data:
                break
            log.trace("http_proxy.relay_back", direction=label, data_len=len(data))
            await dst.send(data)
