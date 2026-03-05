"""Integration test: full SOCKS5 → TunnelClient → TCP → TunnelServer → echo.

Exercises the complete stack:
    App (raw TCP) → SOCKS5 proxy → TunnelClient → Noise IK → TunnelServer
                 → StreamHandler → echo server

Task 7.11
"""

from __future__ import annotations

import struct

import anyio
import anyio.abc
import pytest

from umbra.client.socks import Socks5Server
from umbra.core.crypto import KeyPair
from umbra.core.tunnel import TunnelClient, TunnelServer
from umbra.server.stream_handler import StreamHandler
from umbra.transport.raw.tcp import TcpTransport, _TcpListenerTransport


# ─── Helpers ──────────────────────────────────────────────────────────────────

async def _run_echo_server(host: str, port: int, ready: anyio.Event) -> None:
    async def echo(stream: anyio.abc.ByteStream) -> None:
        try:
            async for chunk in stream:
                await stream.send(chunk)
        except (anyio.EndOfStream, anyio.ClosedResourceError):
            pass
        finally:
            await stream.aclose()

    listener = await anyio.create_tcp_listener(local_host=host, local_port=port)
    ready.set()
    async with listener:
        await listener.serve(echo)


async def _run_tunnel_server(
    server_key: KeyPair,
    listen_addr: str,
    ready: anyio.Event,
    stream_count: int = 1,
) -> None:
    tunnel_server = TunnelServer(server_key)
    listener: _TcpListenerTransport = await TcpTransport().listen(listen_addr)

    async def handle(transport: TcpTransport) -> None:
        try:
            session = await tunnel_server.accept(transport)
        except Exception:
            await transport.close()
            return
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.run)
            for _ in range(stream_count):
                stream, dest = await session.accept_stream()
                tg.start_soon(StreamHandler(stream, dest).run)

    ready.set()
    async with listener:
        await listener.serve(handle)


def _socks5_connect_request(host: str, port: int) -> bytes:
    """Build a SOCKS5 greeting + CONNECT request for host:port."""
    host_b = host.encode()
    greeting = b"\x05\x01\x00"  # version=5, nmethods=1, no-auth
    request = (
        b"\x05\x01\x00\x03"  # VER=5 CMD=CONNECT RSV=0 ATYP=domain
        + bytes([len(host_b)])
        + host_b
        + struct.pack("!H", port)
    )
    return greeting + request


async def _socks5_handshake(stream: anyio.abc.ByteStream, host: str, port: int) -> None:
    """Perform SOCKS5 handshake over an already-connected stream."""
    host_b = host.encode()
    # Send greeting
    await stream.send(b"\x05\x01\x00")
    # Receive server choice
    auth_choice = await stream.receive(2)
    assert auth_choice == b"\x05\x00", f"bad auth choice: {auth_choice!r}"

    # Send CONNECT request
    request = (
        b"\x05\x01\x00\x03"
        + bytes([len(host_b)])
        + host_b
        + struct.pack("!H", port)
    )
    await stream.send(request)

    # Receive reply (at least 10 bytes for IPv4 reply)
    reply_head = await stream.receive(10)
    assert reply_head[1] == 0x00, f"SOCKS5 connect failed, rep={reply_head[1]:#x}"


# ─── Tests ────────────────────────────────────────────────────────────────────

@pytest.mark.integration
async def test_socks5_single_request() -> None:
    """SOCKS5 proxy → tunnel → echo: single request/response round-trip."""
    server_key = KeyPair.generate()
    client_key = KeyPair.generate()

    ECHO_PORT = 19920
    TUNNEL_PORT = 19921
    SOCKS_PORT = 19922

    echo_ready = anyio.Event()
    tunnel_ready = anyio.Event()

    async with anyio.create_task_group() as tg:
        # Start echo server
        tg.start_soon(_run_echo_server, "127.0.0.1", ECHO_PORT, echo_ready)
        await echo_ready.wait()

        # Start tunnel server
        tg.start_soon(
            _run_tunnel_server,
            server_key,
            f"127.0.0.1:{TUNNEL_PORT}",
            tunnel_ready,
        )
        await tunnel_ready.wait()

        # Connect TunnelClient to tunnel server
        transport = TcpTransport()
        await transport.connect(f"127.0.0.1:{TUNNEL_PORT}")
        client = TunnelClient(client_key, server_key.public)
        await client.connect(transport)
        tg.start_soon(client.run)

        # Start SOCKS5 proxy in background
        socks_ready = anyio.Event()

        async def _start_socks() -> None:
            async def conn_fn(destination: str) -> object:
                return await client.open_stream(destination)

            socks = Socks5Server(f"127.0.0.1:{SOCKS_PORT}", conn_fn)
            socks_ready.set()
            await socks.serve()

        tg.start_soon(_start_socks)
        await socks_ready.wait()

        # Connect to SOCKS5 and perform handshake targeting the echo server
        async with await anyio.connect_tcp("127.0.0.1", SOCKS_PORT) as socks_conn:
            await _socks5_handshake(socks_conn, "127.0.0.1", ECHO_PORT)

            payload = b"hello socks5 tunnel"
            await socks_conn.send(payload)
            received = await socks_conn.receive(len(payload))

        assert received == payload
        await client.close()
        tg.cancel_scope.cancel()


@pytest.mark.integration
async def test_socks5_multiple_requests() -> None:
    """Two sequential SOCKS5 connections over the same tunnel client."""
    server_key = KeyPair.generate()
    client_key = KeyPair.generate()

    ECHO_PORT = 19930
    TUNNEL_PORT = 19931
    SOCKS_PORT = 19932

    echo_ready = anyio.Event()
    tunnel_ready = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_echo_server, "127.0.0.1", ECHO_PORT, echo_ready)
        await echo_ready.wait()

        tg.start_soon(
            _run_tunnel_server,
            server_key,
            f"127.0.0.1:{TUNNEL_PORT}",
            tunnel_ready,
            2,  # accept up to 2 streams
        )
        await tunnel_ready.wait()

        transport = TcpTransport()
        await transport.connect(f"127.0.0.1:{TUNNEL_PORT}")
        client = TunnelClient(client_key, server_key.public)
        await client.connect(transport)
        tg.start_soon(client.run)

        socks_ready = anyio.Event()

        async def _start_socks() -> None:
            async def conn_fn(destination: str) -> object:
                return await client.open_stream(destination)

            socks = Socks5Server(f"127.0.0.1:{SOCKS_PORT}", conn_fn)
            socks_ready.set()
            await socks.serve()

        tg.start_soon(_start_socks)
        await socks_ready.wait()

        messages = [b"first message", b"second message"]
        for msg in messages:
            async with await anyio.connect_tcp("127.0.0.1", SOCKS_PORT) as conn:
                await _socks5_handshake(conn, "127.0.0.1", ECHO_PORT)
                await conn.send(msg)
                data = await conn.receive(len(msg))
            assert data == msg, f"expected {msg!r}, got {data!r}"

        await client.close()
        tg.cancel_scope.cancel()
