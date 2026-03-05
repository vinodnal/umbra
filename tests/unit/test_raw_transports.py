"""Unit tests for umbra-transport-raw: TcpTransport, TlsTransport, WebSocketTransport.

TCP tests use real loopback sockets (ephemeral port 0) within anyio task groups.
TLS and WebSocket tests are limited to construction and error-path validation.
"""

from __future__ import annotations

import anyio
import anyio.abc
import pytest

from umbra.common.errors import TransportError, TransportDisconnectedError
from umbra.transport.raw.tcp import TcpTransport, _parse_address
from umbra.transport.raw.tls import TlsTransport
from umbra.transport.raw.websocket import WebSocketTransport


# ──────────────────────────────────────────────────────────────────────────────
# _parse_address helper
# ──────────────────────────────────────────────────────────────────────────────


class TestParseAddress:
    def test_simple_ipv4(self) -> None:
        host, port = _parse_address("127.0.0.1:9000")
        assert host == "127.0.0.1"
        assert port == "9000"

    def test_hostname(self) -> None:
        host, port = _parse_address("example.com:443")
        assert host == "example.com"
        assert port == "443"

    def test_ipv6(self) -> None:
        host, port = _parse_address("[::1]:8080")
        assert host == "::1"
        assert port == "8080"

    def test_missing_port_raises(self) -> None:
        with pytest.raises(TransportError):
            _parse_address("127.0.0.1")

    def test_hostname_without_port_raises(self) -> None:
        with pytest.raises(TransportError):
            _parse_address("localhost")


# ──────────────────────────────────────────────────────────────────────────────
# TcpTransport
# ──────────────────────────────────────────────────────────────────────────────


class TestTcpTransport:
    def test_initial_state(self) -> None:
        t = TcpTransport()
        assert not t.is_connected
        assert str(t.transport_id) == "raw-tcp"

    async def test_connect_send_recv_roundtrip(self) -> None:
        """Connect client → server, send data, echo back, verify."""
        received_server: list[bytes] = []

        async def handle(server_t: TcpTransport) -> None:
            data = await server_t.recv()
            received_server.append(data)
            await server_t.send(b"echo:" + data)
            await server_t.close()

        client = TcpTransport()

        async with anyio.create_task_group() as tg:
            # Start listener on random port
            listener = await anyio.create_tcp_listener(local_port=0)
            port = listener.extra(anyio.abc.SocketAttribute.local_port)

            async def server_task() -> None:
                async def _wrap(stream: anyio.abc.ByteStream) -> None:
                    st = TcpTransport()
                    st._stream = stream  # type: ignore[attr-defined]
                    st._on_connected()  # type: ignore[attr-defined]
                    await handle(st)

                await listener.serve(_wrap)

            tg.start_soon(server_task)
            await anyio.sleep(0.05)  # Give server time to start
            await client.connect(f"127.0.0.1:{port}")
            await client.send(b"hello")
            reply = await client.recv()
            await client.close()
            tg.cancel_scope.cancel()

        assert received_server == [b"hello"]
        assert reply == b"echo:hello"

    async def test_is_connected_transitions(self) -> None:
        """is_connected transitions: False → True → False after close."""
        async def handle(stream: anyio.abc.ByteStream) -> None:
            await stream.aclose()

        async with anyio.create_task_group() as tg:
            listener = await anyio.create_tcp_listener(local_port=0)
            port = listener.extra(anyio.abc.SocketAttribute.local_port)
            tg.start_soon(listener.serve, handle)
            await anyio.sleep(0.05)

            client = TcpTransport()
            assert not client.is_connected
            await client.connect(f"127.0.0.1:{port}")
            assert client.is_connected
            await client.close()
            assert not client.is_connected
            tg.cancel_scope.cancel()

    async def test_connect_failure_raises_transport_error(self) -> None:
        """Connecting to a port with no listener raises TransportError."""
        client = TcpTransport()
        with pytest.raises(TransportError):
            await client.connect("127.0.0.1:1")  # port 1 should refuse

    async def test_send_without_connect_raises(self) -> None:
        """Sending without connecting raises TransportError."""
        client = TcpTransport()
        with pytest.raises(TransportError):
            await client.send(b"data")

    async def test_recv_without_connect_raises(self) -> None:
        """Receiving without connecting raises TransportError."""
        client = TcpTransport()
        with pytest.raises(TransportError):
            await client.recv()

    async def test_stats_tracking(self) -> None:
        """bytes_sent and bytes_received are tracked correctly."""
        payload = b"x" * 256

        async def handle(stream: anyio.abc.ByteStream) -> None:
            data = await stream.receive()
            await stream.send(data)
            await stream.aclose()

        async with anyio.create_task_group() as tg:
            listener = await anyio.create_tcp_listener(local_port=0)
            port = listener.extra(anyio.abc.SocketAttribute.local_port)
            tg.start_soon(listener.serve, handle)
            await anyio.sleep(0.05)

            client = TcpTransport()
            await client.connect(f"127.0.0.1:{port}")
            await client.send(payload)
            received = await client.recv()
            await client.close()
            tg.cancel_scope.cancel()

        assert len(received) == len(payload)
        assert client.stats.bytes_sent == len(payload)
        assert client.stats.bytes_received == len(payload)

    async def test_multiple_send_recv(self) -> None:
        """Multiple send/recv calls accumulate data correctly."""
        chunks = [b"chunk1", b"chunk2", b"chunk3"]
        received_all: list[bytes] = []

        async def handle(stream: anyio.abc.ByteStream) -> None:
            for chunk in chunks:
                data = await stream.receive()
                received_all.append(data)
                await stream.send(b"ok")
            await stream.aclose()

        async with anyio.create_task_group() as tg:
            listener = await anyio.create_tcp_listener(local_port=0)
            port = listener.extra(anyio.abc.SocketAttribute.local_port)
            tg.start_soon(listener.serve, handle)
            await anyio.sleep(0.05)

            client = TcpTransport()
            await client.connect(f"127.0.0.1:{port}")
            for chunk in chunks:
                await client.send(chunk)
                ack = await client.recv()
                assert ack == b"ok"
            await client.close()
            tg.cancel_scope.cancel()

        assert received_all == chunks

    async def test_listen_returns_listener_transport(self) -> None:
        """listen() returns an object with a serve() method."""
        t = TcpTransport()
        lt = await t.listen("127.0.0.1:0")
        assert hasattr(lt, "serve")
        await lt._listener.aclose()

    async def test_close_is_idempotent(self) -> None:
        """Closing an unconnected transport should not raise."""
        t = TcpTransport()
        await t.close()  # Should not raise
        await t.close()  # Second close also fine


# ──────────────────────────────────────────────────────────────────────────────
# TlsTransport — construction & error paths only (no real TLS cert needed)
# ──────────────────────────────────────────────────────────────────────────────


class TestTlsTransport:
    def test_initial_state(self) -> None:
        t = TlsTransport()
        assert not t.is_connected
        assert str(t.transport_id) == "raw-tls"

    async def test_connect_failure_raises_transport_error(self) -> None:
        """Connecting to a non-listening port raises TransportError."""
        t = TlsTransport()
        with pytest.raises(TransportError):
            await t.connect("127.0.0.1:1", verify=False)

    async def test_send_without_connect_raises(self) -> None:
        t = TlsTransport()
        with pytest.raises(TransportError):
            await t.send(b"data")

    async def test_close_unconnected_no_raise(self) -> None:
        t = TlsTransport()
        await t.close()  # Should not raise


# ──────────────────────────────────────────────────────────────────────────────
# WebSocketTransport — construction & error paths
# ──────────────────────────────────────────────────────────────────────────────


class TestWebSocketTransport:
    def test_initial_state(self) -> None:
        t = WebSocketTransport()
        assert not t.is_connected
        assert str(t.transport_id) == "raw-ws"

    async def test_connect_to_non_ws_endpoint_raises(self) -> None:
        """Connecting to a plain TCP server should raise TransportError."""
        async def plain_handler(stream: anyio.abc.ByteStream) -> None:
            await stream.aclose()

        async with anyio.create_task_group() as tg:
            listener = await anyio.create_tcp_listener(local_port=0)
            port = listener.extra(anyio.abc.SocketAttribute.local_port)
            tg.start_soon(listener.serve, plain_handler)
            await anyio.sleep(0.05)

            ws = WebSocketTransport()
            with pytest.raises(TransportError):
                await ws.connect(f"ws://127.0.0.1:{port}/")
            tg.cancel_scope.cancel()

    async def test_connect_to_invalid_host_raises(self) -> None:
        """Connecting to a non-existent host should raise TransportError."""
        ws = WebSocketTransport()
        with pytest.raises(TransportError):
            await ws.connect("ws://invalid.umbra.test:9999/")

    async def test_send_without_connect_raises(self) -> None:
        ws = WebSocketTransport()
        with pytest.raises(TransportError):
            await ws.send(b"data")

    async def test_recv_without_connect_raises(self) -> None:
        ws = WebSocketTransport()
        with pytest.raises(TransportError):
            await ws.recv()

    async def test_close_unconnected_no_raise(self) -> None:
        ws = WebSocketTransport()
        await ws.close()  # Should not raise
