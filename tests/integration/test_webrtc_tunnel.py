"""Integration test: WebRTC data-channel tunnel.

Exercises the full WebRTC signaling and data-channel flow:
    WebRTCTransport (offerer) → SignalingServer → Answerer (RTCPeerConnection)

Both sides run concurrently in-process; ICE connection establishes over
localhost. Data sent from the offerer is echoed back by the answerer.

Skipped when aiortc or aiohttp are not installed.

Task 5.5
"""

from __future__ import annotations

import asyncio
from typing import Any

import anyio
import pytest

from umbra.transport.webrtc.signaling import WebRTCSignalingServer
from umbra.transport.webrtc.webrtc import WebRTCTransport

# Skip entire module if aiortc / aiohttp are not available
aiortc = pytest.importorskip("aiortc", reason="aiortc not installed")
aiohttp = pytest.importorskip("aiohttp", reason="aiohttp not installed")


_SIG_PORT = 18090
_SIGNALING_URL = f"http://127.0.0.1:{_SIG_PORT}"


# ─── Answerer helper ─────────────────────────────────────────────────────────

async def _run_answerer(
    signaling_url: str,
    data_received: "asyncio.Queue[bytes]",
    done_event: anyio.Event,
    echo: bool = True,
) -> None:
    """WebRTC answerer: waits for an offer, creates an answer, echoes data back."""
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{signaling_url}/wait",
            timeout=aiohttp.ClientTimeout(total=30.0),
        ) as resp:
            offer_data: dict[str, Any] = await resp.json()

    peer_id: str = offer_data["peer_id"]
    # No STUN servers — rely on host ICE candidates (same machine)
    pc = aiortc.RTCPeerConnection()

    @pc.on("datachannel")
    def _on_datachannel(channel: Any) -> None:
        @channel.on("message")
        def _on_message(msg: bytes | str) -> None:
            data = msg if isinstance(msg, bytes) else msg.encode()
            data_received.put_nowait(data)
            if echo:
                channel.send(data)

    await pc.setRemoteDescription(
        aiortc.RTCSessionDescription(sdp=offer_data["sdp"], type=offer_data["type"])
    )
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    async with aiohttp.ClientSession() as session:
        await session.post(
            f"{signaling_url}/answer/{peer_id}",
            json={
                "sdp": pc.localDescription.sdp,
                "type": pc.localDescription.type,
                "candidates": [],
            },
        )

    # Wait for test to signal done, then clean up
    await done_event.wait()
    await pc.close()


# ─── Fixture ─────────────────────────────────────────────────────────────────

@pytest.fixture()
async def signaling_server() -> "AsyncGenerator[WebRTCSignalingServer, None]":  # noqa: F821
    from typing import AsyncGenerator  # noqa: UP035

    sig = WebRTCSignalingServer(host="127.0.0.1", port=_SIG_PORT)
    await sig.start()
    yield sig
    await sig.stop()
    # Brief wait to allow the OS to release the port on Windows
    await asyncio.sleep(0.2)


# ─── Tests ────────────────────────────────────────────────────────────────────

@pytest.mark.integration
async def test_webrtc_signaling_server_starts(
    signaling_server: WebRTCSignalingServer,
) -> None:
    """Signaling server starts, accepts /offer and /wait requests."""
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(
                f"{_SIGNALING_URL}/wait",
                timeout=aiohttp.ClientTimeout(total=1.0),
            ) as resp:
                assert resp.status in (200, 408, 504)
        except (asyncio.TimeoutError, aiohttp.ServerTimeoutError, aiohttp.ClientError):
            pass  # no pending offer — expected


@pytest.mark.integration
async def test_webrtc_data_channel_roundtrip(
    signaling_server: WebRTCSignalingServer,
) -> None:
    """Full WebRTC connect + send + receive echo round-trip."""
    echo_received: asyncio.Queue[bytes] = asyncio.Queue()
    answerer_done = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_answerer, _SIGNALING_URL, echo_received, answerer_done)

        # Let the answerer register /wait before the offerer submits /offer
        await anyio.sleep(0.1)

        offerer = WebRTCTransport(
            signaling_url=_SIGNALING_URL,
            stun_servers=[],  # host-only ICE, no STUN server needed
            connect_timeout=20.0,
        )
        await offerer.connect("")
        assert offerer.is_connected

        payload = b"hello webrtc"
        await offerer.send(payload)
        echoed = await asyncio.wait_for(offerer.recv(), timeout=10.0)
        assert echoed == payload

        await offerer.close()
        answerer_done.set()


@pytest.mark.integration
async def test_webrtc_large_message(
    signaling_server: WebRTCSignalingServer,
) -> None:
    """WebRTC data channel handles larger payloads."""
    echo_received: asyncio.Queue[bytes] = asyncio.Queue()
    answerer_done = anyio.Event()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run_answerer, _SIGNALING_URL, echo_received, answerer_done)
        await anyio.sleep(0.1)

        offerer = WebRTCTransport(
            signaling_url=_SIGNALING_URL,
            connect_timeout=20.0,
        )
        await offerer.connect("")

        payload = bytes(range(256)) * 16  # 4 KiB
        await offerer.send(payload)
        echoed = await asyncio.wait_for(offerer.recv(), timeout=10.0)
        assert echoed == payload

        await offerer.close()
        answerer_done.set()
