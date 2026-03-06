"""WebRTC transport config.

Re-exports and extends the common WebRTCConfig with richer field docs.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import ConfigDict, Field

from umbra.common.config import BaseTransportConfig


class IceServer(BaseTransportConfig):
    """A single ICE server (STUN or TURN) definition."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    urls: str | list[str] = ""
    username: str = ""
    credential: str = ""


class WebRTCConfig(BaseTransportConfig):
    """Configuration for the WebRTC data-channel transport."""

    signaling_url: str = ""
    """HTTP base URL of the signaling server.
    Example: ``"http://relay.example.com:8090"``
    The client will POST to ``{signaling_url}/offer``.
    """

    stun_servers: list[str] = Field(default_factory=lambda: ["stun:stun.l.google.com:19302"])
    """List of STUN server URIs for ICE candidate gathering."""

    turn_servers: list[dict[str, Any]] = Field(default_factory=list)
    """List of TURN server dicts with keys ``urls``, ``username``, ``credential``."""

    channel_name: str = "umbra"
    """RTCDataChannel label (must match between client and server)."""

    connect_timeout: float = 30.0
    """Seconds to wait for the data channel to open."""

    signaling_timeout: float = 60.0
    """Seconds to wait for a signaling answer."""

    ice_transport_policy: str = "all"
    """``"all"`` to attempt direct P2P, ``"relay"`` to force TURN."""


class WebRTCSignalingConfig(BaseTransportConfig):
    """Configuration for the built-in WebRTC signaling server."""

    listen: str = "0.0.0.0:8090"
    """Address for the aiohttp signaling server."""

    offer_timeout: float = 60.0
    """Seconds a pending offer waits for an answer."""

    poll_timeout: float = 30.0
    """Long-poll timeout for answerers waiting for an offer."""


__all__ = ["IceServer", "WebRTCConfig", "WebRTCSignalingConfig"]
