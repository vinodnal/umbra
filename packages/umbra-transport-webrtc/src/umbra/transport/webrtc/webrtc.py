"""WebRTC transport stub.

Tunnels data over WebRTC data channels — P2P when possible,
TURN-relayed when behind symmetric NAT.

Architecture:
    - Signaling via a lightweight WebSocket signaling server (or the Umbra API)
    - aiortc for the WebRTC stack
    - SCTP data channel (reliable, ordered) carries tunnel frames
    - ICE with STUN/TURN for NAT traversal

Advantages over raw TCP:
    - Bypasses port-based firewalls (WebRTC uses DTLS/SRTP over UDP)
    - Hard to distinguish from browser-originated WebRTC traffic
    - P2P drastically reduces server infrastructure needs
"""

from __future__ import annotations

from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("webrtc")


class WebRTCTransport(BaseTransport):
    """WebRTC data channel transport (stub).

    TODO: Implement using aiortc.
    See docs/ARCHITECTURE.md §14.
    """

    def __init__(
        self,
        signaling_url: str = "",
        stun_servers: list[str] | None = None,
        turn_servers: list[dict] | None = None,
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._signaling_url = signaling_url
        self._stun = stun_servers or ["stun:stun.l.google.com:19302"]
        self._turn = turn_servers or []

    async def connect(self, address: str, **kwargs: object) -> None:
        raise TransportError(
            "WebRTCTransport is not yet implemented. "
            "See docs/ARCHITECTURE.md §14."
        )

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        raise TransportError("WebRTCTransport.send() not implemented")

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        raise TransportError("WebRTCTransport.recv() not implemented")
