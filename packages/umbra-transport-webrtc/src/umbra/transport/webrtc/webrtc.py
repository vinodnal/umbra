"""WebRTC data-channel transport — full implementation.

Note: This module requires asyncio due to aiortc and aiohttp dependencies.
Migration to anyio is not currently feasible unless upstream libraries support
it. All async methods and event loop constructs are asyncio-based and not
compatible with other async frameworks.

Tunnels data over a WebRTC SCTP data channel (reliable, ordered).
Uses aiortc for the WebRTC stack and a lightweight WebSocket signaling
server (or the Umbra API) for SDP/ICE exchange.

Architecture:
    Offerer (client):
      1. Create RTCPeerConnection + DataChannel "umbra"
      2. Create SDP offer, set as local description
      3. POST offer to signaling URL
      4. Receive SDP answer + remote ICE candidates from signaling
      5. Wait for data channel to open → transport ready

    Answerer (server):
      1. POST /register to signaling to get a slot
      2. Wait for offer (GET /wait)
      3. Create RTCPeerConnection, set remote desc, create answer
      4. Return answer via signaling
      5. Exchange ICE candidates

Signaling URL format:
    ws://host:port/signal/<peer_id>   OR
    http://host:port/offer            (simple HTTP mode)

Requirements: aiortc >= 1.9, aiohttp >= 3.9
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any
import uuid

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport
from umbra.transport.webrtc.config import WebRTCConfig

log = get_logger(__name__)
_TRANSPORT_ID = TransportId("webrtc")

# Lazy imports so the package doesn't break if aiortc isn't installed
_aiortc: Any = None
_aiohttp: Any = None


def _imports() -> tuple[Any, Any]:
    global _aiortc, _aiohttp
    if _aiortc is None:
        try:
            import aiohttp
            import aiortc

            _aiortc = aiortc
            _aiohttp = aiohttp
        except ImportError as exc:
            raise TransportError(
                "WebRTC transport requires additional dependencies: pip install aiortc aiohttp"
            ) from exc
    return _aiortc, _aiohttp


class WebRTCTransport(BaseTransport):
    """WebRTC data channel transport.

    Sends and receives tunnel frames over an RTCDataChannel, establishing
    the connection through a signaling server.

    Args:
        signaling_url: HTTP URL of the signaling endpoint.
                       Example: ``"http://localhost:8090/signal"``
        stun_servers:  List of STUN server URLs.
        turn_servers:  List of TURN server dicts with keys
                       ``{urls, username, credential}``.
        channel_name:  RTCDataChannel label (default ``"umbra"``).
        connect_timeout: Seconds to wait for the data channel to open.
    """

    config_model = WebRTCConfig

    def __init__(
        self,
        signaling_url: str = "",
        stun_servers: list[str] | None = None,
        turn_servers: list[dict[str, Any]] | None = None,
        channel_name: str = "umbra",
        connect_timeout: float = 30.0,
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._signaling_url = signaling_url
        self._stun = stun_servers if stun_servers is not None else ["stun:stun.l.google.com:19302"]
        self._turn = turn_servers or []
        self._channel_name = channel_name
        self._connect_timeout = connect_timeout
        self._pc: Any = None  # RTCPeerConnection
        self._channel: Any = None  # RTCDataChannel
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._peer_id: str = ""

    # ─────────────────────────────────────────── Transport interface ────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect to a peer via WebRTC signaling.

        Args:
            address: Peer ID or signaling server address.
                     If it looks like a URL, it overrides ``signaling_url``.
        """
        aiortc, aiohttp = _imports()

        signaling_url = self._signaling_url or address
        if not signaling_url:
            raise TransportError(
                "WebRTCTransport: 'signaling_url' must be set. "
                "Example: 'http://my-server:8090/signal'"
            )

        log.info("webrtc.connecting", signaling=signaling_url)
        self._peer_id = str(uuid.uuid4())[:8]

        ice_servers = [aiortc.RTCIceServer(urls=url) for url in self._stun]
        for t in self._turn:
            ice_servers.append(
                aiortc.RTCIceServer(
                    urls=t["urls"],
                    username=t.get("username", ""),
                    credential=t.get("credential", ""),
                )
            )

        config = aiortc.RTCConfiguration(iceServers=ice_servers)
        self._pc = aiortc.RTCPeerConnection(configuration=config)

        # Create reliable ordered data channel
        self._channel = self._pc.createDataChannel(
            self._channel_name,
            ordered=True,
        )

        channel_open = asyncio.Event()

        @self._channel.on("open")  # type: ignore[untyped-decorator]
        def _on_open() -> None:
            log.debug("webrtc.channel_open")
            channel_open.set()

        @self._channel.on("message")  # type: ignore[untyped-decorator]
        def _on_message(msg: bytes | str) -> None:
            data = msg if isinstance(msg, bytes) else msg.encode()
            self._record_received(len(data))
            self._recv_queue.put_nowait(data)

        @self._pc.on("connectionstatechange")  # type: ignore[untyped-decorator]
        async def _on_state() -> None:
            state = self._pc.connectionState
            log.debug("webrtc.state_change", state=state)
            if state in ("failed", "closed"):
                self._on_disconnected()

        # Create offer and signal it
        offer = await self._pc.createOffer()
        await self._pc.setLocalDescription(offer)

        # Exchange SDP via signaling server
        async with aiohttp.ClientSession() as session:
            payload = {
                "peer_id": self._peer_id,
                "sdp": self._pc.localDescription.sdp,
                "type": self._pc.localDescription.type,
            }
            async with session.post(
                f"{signaling_url}/offer",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self._connect_timeout),
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    raise TransportError(f"WebRTC signaling failed ({resp.status}): {body}")
                answer_data: dict[str, Any] = await resp.json()

        answer = aiortc.RTCSessionDescription(
            sdp=answer_data["sdp"],
            type=answer_data["type"],
        )
        await self._pc.setRemoteDescription(answer)

        # Add remote ICE candidates if provided
        for candidate in answer_data.get("candidates", []):
            await self._pc.addIceCandidate(aiortc.RTCIceCandidate(**candidate))

        # Wait for channel to open
        try:
            await asyncio.wait_for(channel_open.wait(), timeout=self._connect_timeout)
        except TimeoutError as exc:
            raise TransportError(
                f"WebRTC data channel did not open within {self._connect_timeout}s"
            ) from exc

        self._on_connected()
        log.info("webrtc.connected", peer_id=self._peer_id)

    async def send(self, data: bytes) -> None:
        """Send raw bytes over the WebRTC data channel."""
        self._ensure_connected()
        if self._channel is None or self._channel.readyState != "open":
            raise TransportError("WebRTC data channel is not open")
        self._channel.send(data)
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Return next received data chunk from the data channel."""
        self._ensure_connected()
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=300.0)
        except TimeoutError as exc:
            raise TransportDisconnectedError("WebRTC recv timed out (5 min idle)") from exc
        return data

    async def close(self) -> None:
        if self._channel:
            with contextlib.suppress(Exception):
                self._channel.close()
        if self._pc:
            with contextlib.suppress(Exception):
                await self._pc.close()
        self._channel = None
        self._pc = None
        await super().close()
        log.debug("webrtc.closed")
