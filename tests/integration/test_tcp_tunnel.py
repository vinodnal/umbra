"""Integration tests for the full TCP tunnel stack.

Tests exercise the complete pipeline without external network access:
    TunnelClient →[TCP]→ Noise IK →[Mux]→ TunnelServer → StreamHandler → echo server
"""

from __future__ import annotations

import anyio
import anyio.abc
import pytest

from umbra.core.crypto import KeyPair
from umbra.core.tunnel import TunnelClient, TunnelServer
from umbra.server.stream_handler import StreamHandler
from umbra.transport.raw.tcp import TcpTransport, _TcpListenerTransport


# ─── Echo server helper ────────────────────────────────────────────────────────

async def _run_echo_server(host: str, port: int, ready: anyio.Event) -> None:
    """TCP echo server: reflects every received chunk back to the sender."""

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


# ─── Tunnel server helper ──────────────────────────────────────────────────────

async def _run_tunnel_server(
    server_key: KeyPair,
    listen_addr: str,
    ready: anyio.Event,
    stream_count: int = 1,
    allowed_keys: set[bytes] | None = None,
    reject_event: anyio.Event | None = None,
) -> None:
    """Accept TCP connections, do Noise handshake, relay up to stream_count streams."""
    tunnel_server = TunnelServer(server_key, allowed_keys=allowed_keys)
    listener: _TcpListenerTransport = await TcpTransport().listen(listen_addr)

    async def handle(transport: TcpTransport) -> None:
        from umbra.common.errors import HandshakeError

        try:
            session = await tunnel_server.accept(transport)
        except HandshakeError:
            if reject_event is not None:
                reject_event.set()
            await transport.close()  # close so the client unblocks
            return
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


# ─── Tests ────────────────────────────────────────────────────────────────────

@pytest.mark.integration
async def test_noise_handshake_and_single_stream() -> None:
    """Full Noise IK handshake + one stream round-trip through echo server."""
    server_key = KeyPair.generate()
    client_key = KeyPair.generate()

    TUNNEL_PORT = 19901
    ECHO_PORT = 19902

    server_ready = anyio.Event()
    echo_ready = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_echo_server, "127.0.0.1", ECHO_PORT, echo_ready)
        await echo_ready.wait()

        tg.start_soon(
            _run_tunnel_server,
            server_key,
            f"127.0.0.1:{TUNNEL_PORT}",
            server_ready,
        )
        await server_ready.wait()

        transport = TcpTransport()
        await transport.connect(f"127.0.0.1:{TUNNEL_PORT}")

        client = TunnelClient(client_key, server_key.public)
        await client.connect(transport)
        tg.start_soon(client.run)  # drive mux receive loop

        stream = await client.open_stream(f"127.0.0.1:{ECHO_PORT}")
        await stream.send(b"hello umbra")
        data = await stream.recv()
        assert data == b"hello umbra"

        await stream.close()
        await client.close()
        tg.cancel_scope.cancel()


@pytest.mark.integration
async def test_multiple_concurrent_streams() -> None:
    """Yamux multiplexer handles N concurrent streams independently."""
    server_key = KeyPair.generate()
    client_key = KeyPair.generate()

    TUNNEL_PORT = 19903
    ECHO_PORT = 19904
    N = 5

    server_ready = anyio.Event()
    echo_ready = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_echo_server, "127.0.0.1", ECHO_PORT, echo_ready)
        await echo_ready.wait()

        tg.start_soon(
            _run_tunnel_server,
            server_key,
            f"127.0.0.1:{TUNNEL_PORT}",
            server_ready,
            N,  # stream_count
        )
        await server_ready.wait()

        transport = TcpTransport()
        await transport.connect(f"127.0.0.1:{TUNNEL_PORT}")

        client = TunnelClient(client_key, server_key.public)
        await client.connect(transport)
        tg.start_soon(client.run)  # drive mux receive loop

        async def roundtrip(idx: int) -> None:
            msg = f"stream-{idx:02d}-payload".encode()
            s = await client.open_stream(f"127.0.0.1:{ECHO_PORT}")
            await s.send(msg)
            resp = await s.recv()
            assert resp == msg, f"Stream {idx}: got {resp!r}, want {msg!r}"
            await s.close()

        async with anyio.create_task_group() as stg:
            for i in range(N):
                stg.start_soon(roundtrip, i)

        await client.close()
        tg.cancel_scope.cancel()


@pytest.mark.integration
async def test_unauthorized_client_rejected() -> None:
    """Server with allowed_keys set rejects an unknown client key."""
    server_key = KeyPair.generate()
    other_key = KeyPair.generate()

    TUNNEL_PORT = 19905

    # Server only allows 'other_key'; test client use a completely different key
    allowed_keys: set[bytes] = {other_key.public}
    reject_event = anyio.Event()
    server_ready = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(
            _run_tunnel_server,
            server_key,
            f"127.0.0.1:{TUNNEL_PORT}",
            server_ready,
            1,
            allowed_keys,
            reject_event,
        )
        await server_ready.wait()

        unknown_key = KeyPair.generate()
        transport = TcpTransport()
        await transport.connect(f"127.0.0.1:{TUNNEL_PORT}")
        client = TunnelClient(unknown_key, server_key.public)

        # connect() will block until server closes or sends a reply
        # Server rejects & closes transport so this will complete quickly
        with anyio.move_on_after(3.0):
            try:
                await client.connect(transport)
            except Exception:
                pass  # expected — server rejects unknown key
        await client.close()

        with anyio.move_on_after(2.0):
            await reject_event.wait()

        assert reject_event.is_set(), "Server did not reject the unauthorized client"
        tg.cancel_scope.cancel()


@pytest.mark.integration
async def test_two_sequential_clients() -> None:
    """Server handles a second client after the first one cleanly disconnects."""
    server_key = KeyPair.generate()

    TUNNEL_PORT = 19906
    ECHO_PORT = 19907

    server_ready = anyio.Event()
    echo_ready = anyio.Event()

    tunnel_server = TunnelServer(server_key)
    listener: _TcpListenerTransport = await TcpTransport().listen(
        f"127.0.0.1:{TUNNEL_PORT}"
    )

    async def handle(transport: TcpTransport) -> None:
        try:
            session = await tunnel_server.accept(transport)
        except Exception:
            return
        async with anyio.create_task_group() as tg:
            tg.start_soon(session.run)
            stream, dest = await session.accept_stream()
            tg.start_soon(StreamHandler(stream, dest).run)

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_echo_server, "127.0.0.1", ECHO_PORT, echo_ready)
        await echo_ready.wait()

        async def serve() -> None:
            server_ready.set()
            async with listener:
                await listener.serve(handle)

        tg.start_soon(serve)
        await server_ready.wait()

        for round_idx in range(2):
            key = KeyPair.generate()
            tr = TcpTransport()
            await tr.connect(f"127.0.0.1:{TUNNEL_PORT}")
            c = TunnelClient(key, server_key.public)
            await c.connect(tr)
            # Run mux loop in a child scope; cancel it when this round is done
            async with anyio.create_task_group() as ctg:
                ctg.start_soon(c.run)
                s = await c.open_stream(f"127.0.0.1:{ECHO_PORT}")
                msg = f"round-{round_idx}".encode()
                await s.send(msg)
                resp = await s.recv()
                assert resp == msg
                await s.close()
                await c.close()
                ctg.cancel_scope.cancel()

        tg.cancel_scope.cancel()
