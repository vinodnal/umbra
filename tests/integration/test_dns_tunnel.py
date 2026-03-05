"""Integration test: DNS tunnel client ↔ DnsTunnelServer.

Exercises the full DNS tunnel protocol:
    DnsTransport (client) → UDP DNS queries → DnsTunnelServer
                          ← downstream poll responses ←

The server echoes every upstream frame back downstream via the
set_frame_callback / put_downstream API.

Task 6.6
"""

from __future__ import annotations

import asyncio

import pytest

from umbra.transport.dns.dns import DnsTransport
from umbra.transport.dns.server import DnsTunnelServer

# Use a high port to avoid requiring admin privileges
_DNS_PORT = 15353
_DOMAIN = "tunnel.test"


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture()
async def echo_dns_server() -> "AsyncGenerator[DnsTunnelServer, None]":  # noqa: F821
    """DnsTunnelServer that echoes each upstream frame back downstream."""
    from typing import AsyncGenerator

    server = DnsTunnelServer(domain=_DOMAIN, bind_host="127.0.0.1", bind_port=_DNS_PORT)

    async def _on_frame(token: str, data: bytes) -> None:
        # Called via _dispatch_frame which awaits us — echo back downstream
        await server.put_downstream(token, data)

    server.set_frame_callback(_on_frame)
    await server.start()

    yield server

    await server.stop()


def _make_client() -> DnsTransport:
    return DnsTransport(
        domain=_DOMAIN,
        resolver=f"127.0.0.1:{_DNS_PORT}",
        poll_interval=50,      # 50 ms polling for faster tests
        max_label_wait=3.0,
    )


# ─── Tests ────────────────────────────────────────────────────────────────────

@pytest.mark.integration
async def test_dns_session_establishment(echo_dns_server: DnsTunnelServer) -> None:
    """DnsTransport.connect() establishes a session with the server."""
    client = _make_client()
    await client.connect("")
    assert client.is_connected
    assert client._session != ""
    await client.close()


@pytest.mark.integration
async def test_dns_send_recv_roundtrip(echo_dns_server: DnsTunnelServer) -> None:
    """Single upstream send is echoed back as downstream data."""
    client = _make_client()
    await client.connect("")

    payload = b"hello dns tunnel"
    await client.send(payload)

    # Server echoes it back; recv() should return the same bytes
    received = await asyncio.wait_for(client.recv(), timeout=5.0)
    assert received == payload, f"expected {payload!r}, got {received!r}"

    await client.close()


@pytest.mark.integration
async def test_dns_multiple_sends(echo_dns_server: DnsTunnelServer) -> None:
    """Multiple sequential sends are all echoed back in order."""
    client = _make_client()
    await client.connect("")

    messages = [b"msg1", b"second", b"umbra-dns-test"]
    for msg in messages:
        await client.send(msg)
        received = await asyncio.wait_for(client.recv(), timeout=5.0)
        assert received == msg, f"expected {msg!r}, got {received!r}"

    await client.close()


@pytest.mark.integration
async def test_dns_multi_label_fragmentation(echo_dns_server: DnsTunnelServer) -> None:
    """Payloads larger than one DNS label are fragmented upstream and echoed back.

    Uses 105 bytes (3 upstream labels, 168-char b32 downstream → fits in TXT).
    """
    client = _make_client()
    await client.connect("")

    # 105 bytes → ceil(105/35) = 3 upstream labels; b32enc = 168 chars (< 255 TXT limit)
    payload = bytes(range(105))
    await client.send(payload)

    received = await asyncio.wait_for(client.recv(), timeout=8.0)
    assert received == payload

    await client.close()


@pytest.mark.integration
async def test_dns_close_sends_fin(echo_dns_server: DnsTunnelServer) -> None:
    """close() sends a FIN control query (no crash, clean teardown)."""
    client = _make_client()
    await client.connect("")
    # close should complete without raising
    await asyncio.wait_for(client.close(), timeout=5.0)
    assert not client.is_connected
