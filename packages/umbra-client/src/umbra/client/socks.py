"""SOCKS5 proxy server — accepts browser/app connections and relays through tunnel.

SOCKS5 protocol (RFC 1928):
    Client greeting  → Server auth choice → Client request → Server reply → relay

Supported:
    AUTH: No authentication (0x00)
    CMD:  CONNECT (0x01) only
    ATYP: IPv4 (0x01), DOMAIN (0x03), IPv6 (0x04)
"""

from __future__ import annotations

import contextlib
import ipaddress
import struct
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

import anyio
import anyio.abc

from umbra.common.errors import ProtocolError, TransportError
from umbra.common.logging import get_logger

log = get_logger(__name__)

# ── SOCKS5 constants ──────────────────────────────────────────────────────────
_SOCKS5_VERSION = 0x05
_AUTH_NONE = 0x00
_AUTH_UNACCEPTABLE = 0xFF
_CMD_CONNECT = 0x01
_ATYP_IPV4 = 0x01
_ATYP_DOMAIN = 0x03
_ATYP_IPV6 = 0x04
_REP_OK = 0x00
_REP_GENERAL_FAILURE = 0x01
_REP_CONN_REFUSED = 0x05
_REP_CMD_NOT_SUPPORTED = 0x07

# ── HTTP CONNECT constants ────────────────────────────────────────────────────
_HTTP_200 = b"HTTP/1.1 200 Connection Established\r\n\r\n"
_HTTP_503 = b"HTTP/1.1 503 Service Unavailable\r\n\r\n"


class Socks5Server:
    """SOCKS5 proxy that accepts local app connections.

    For each CONNECT request it calls the provided ``connect_fn(destination)``
    coroutine, which should return an object with ``send()`` and ``recv()``
    methods (e.g., a ``TunnelStream``).

    Usage::

        async def handle(dest: str) -> TunnelStream:
            return await tunnel_client.open_stream(dest)

        server = Socks5Server("127.0.0.1:1080", handle)
        await server.serve()
    """

    def __init__(
        self,
        listen_addr: str,
        connect_fn: Callable[[str], Awaitable[Any]],
    ) -> None:
        self._listen_addr = listen_addr
        self._connect_fn = connect_fn

    async def serve(self) -> None:
        """Start listening for SOCKS5 connections."""
        host, port_str = listen_addr_split(self._listen_addr)
        log.info("socks5.listening", host=host, port=int(port_str))

        async def handler(stream: anyio.abc.ByteStream) -> None:
            try:
                await self._handle_connection(stream)
            except (OSError, TransportError, ProtocolError) as exc:
                log.warning("socks5.connection_error", error=str(exc))
                await stream.aclose()

        listener = await anyio.create_tcp_listener(local_host=host, local_port=int(port_str))
        async with listener:
            await listener.serve(handler)

    async def _handle_connection(self, stream: anyio.abc.ByteStream) -> None:
        # ── Greeting ─────────────────────────────────────────────────────────
        greeting = await _recv_exactly(stream, 2)
        version, n_methods = greeting
        log.trace("socks5.greeting", version=version, n_methods=n_methods)
        if version != _SOCKS5_VERSION:
            raise ProtocolError(f"SOCKS5: unexpected version byte {version:#x}")
        methods = await _recv_exactly(stream, n_methods)

        if _AUTH_NONE not in methods:
            await stream.send(bytes([_SOCKS5_VERSION, _AUTH_UNACCEPTABLE]))
            log.warning("socks5.auth_rejected", reason="client requires authentication")
            raise ProtocolError("SOCKS5: client requires authentication")
        await stream.send(bytes([_SOCKS5_VERSION, _AUTH_NONE]))

        # ── Request ───────────────────────────────────────────────────────────
        req_header = await _recv_exactly(stream, 4)
        version, cmd, _rsv, atyp = req_header
        log.trace("socks5.request", cmd=f"{cmd:#x}", atyp=f"{atyp:#x}")
        if cmd != _CMD_CONNECT:
            await stream.send(_socks5_reply(_REP_CMD_NOT_SUPPORTED))
            log.warning("socks5.cmd_rejected", cmd=f"{cmd:#x}")
            raise ProtocolError(f"SOCKS5: unsupported command {cmd:#x}")

        destination = await _read_destination(stream, atyp)

        # ── Connect tunnel ────────────────────────────────────────────────────
        log.debug("socks5.connect", destination=destination)
        try:
            tunnel_stream = await self._connect_fn(destination)
        except (TransportError, OSError) as exc:  # tunnel connection refused or network error
            await stream.send(_socks5_reply(_REP_CONN_REFUSED))
            msg = f"SOCKS5: failed to open tunnel to {destination!r}: {exc}"
            raise TransportError(msg) from exc

        await stream.send(_socks5_reply(_REP_OK))
        log.info("socks5.relaying", destination=destination)

        # ── Relay bytes ───────────────────────────────────────────────────────
        async with anyio.create_task_group() as tg:
            tg.start_soon(_relay_socks_to_tunnel, stream, tunnel_stream)
            tg.start_soon(_relay_tunnel_to_socks, tunnel_stream, stream)
        log.debug("socks5.relay_ended", destination=destination)


async def _relay_socks_to_tunnel(src: anyio.abc.ByteStream, dst: object) -> None:
    with contextlib.suppress(Exception):
        while True:
            data = await src.receive(max_bytes=65535)
            if not data:
                break
            log.trace("socks5.relay.client_to_tunnel", data_len=len(data))
            await dst.send(data)  # type: ignore[attr-defined]
    with contextlib.suppress(Exception):
        await dst.close()  # type: ignore[attr-defined]


async def _relay_tunnel_to_socks(src: object, dst: anyio.abc.ByteStream) -> None:
    with contextlib.suppress(Exception):
        while True:
            data = await src.recv()  # type: ignore[attr-defined]
            if not data:
                break
            log.trace("socks5.relay.tunnel_to_client", data_len=len(data))
            await dst.send(data)
    with contextlib.suppress(Exception):
        await dst.aclose()


async def _recv_exactly(stream: anyio.abc.ByteStream, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = await stream.receive(max_bytes=n - len(data))
        if not chunk:
            raise ProtocolError("SOCKS5: connection closed prematurely")
        data += chunk
    return data


async def _read_destination(stream: anyio.abc.ByteStream, atyp: int) -> str:
    if atyp == _ATYP_IPV4:
        addr_bytes = await _recv_exactly(stream, 4)
        host = str(ipaddress.IPv4Address(addr_bytes))
        log.trace("socks5.destination.ipv4", host=host)
    elif atyp == _ATYP_DOMAIN:
        length_byte = await _recv_exactly(stream, 1)
        domain = await _recv_exactly(stream, length_byte[0])
        host = domain.decode("ascii")
        log.trace("socks5.destination.domain", host=host)
    elif atyp == _ATYP_IPV6:
        addr_bytes = await _recv_exactly(stream, 16)
        host = f"[{ipaddress.IPv6Address(addr_bytes)}]"
        log.trace("socks5.destination.ipv6", host=host)
    else:
        log.warning("socks5.unknown_atyp", atyp=f"{atyp:#x}")
        raise ProtocolError(f"SOCKS5: unknown address type {atyp:#x}")

    port_bytes = await _recv_exactly(stream, 2)
    port = struct.unpack(">H", port_bytes)[0]
    return f"{host}:{port}"


def _socks5_reply(rep: int) -> bytes:
    return bytes(
        [
            _SOCKS5_VERSION,
            rep,
            0x00,
            _ATYP_IPV4,
            0,
            0,
            0,
            0,  # bind addr: 0.0.0.0
            0,
            0,  # bind port: 0
        ]
    )


def listen_addr_split(addr: str) -> tuple[str, str]:
    if addr.startswith("["):
        bracket = addr.index("]")
        return addr[1:bracket], addr[bracket + 2 :]
    host, _, port = addr.rpartition(":")
    return host or "127.0.0.1", port
