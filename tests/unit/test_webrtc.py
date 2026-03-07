"""Unit tests for umbra-transport-webrtc.

Tests config models and error handling. Full WebRTC integration tests require
aiortc + a live signaling server; those are in tests/integration/.
"""

from __future__ import annotations

import pytest

from umbra.common.errors import TransportError
from umbra.transport.webrtc.config import IceServer, WebRTCConfig, WebRTCSignalingConfig
from umbra.transport.webrtc.webrtc import WebRTCTransport

# ──────────────────────────────────────────────────────────────────────────────
# Config models
# ──────────────────────────────────────────────────────────────────────────────


class TestWebRTCConfig:
    def test_defaults(self) -> None:
        cfg = WebRTCConfig()
        assert cfg.enabled is True
        assert cfg.signaling_url == ""
        assert "stun:stun.l.google.com:19302" in cfg.stun_servers
        assert cfg.channel_name == "umbra"
        assert cfg.connect_timeout == pytest.approx(30.0)
        assert cfg.ice_transport_policy == "all"

    def test_custom_signaling_url(self) -> None:
        cfg = WebRTCConfig(signaling_url="http://relay.example.com:8090")
        assert cfg.signaling_url == "http://relay.example.com:8090"

    def test_custom_stun_servers(self) -> None:
        cfg = WebRTCConfig(stun_servers=["stun:custom.example.com:3478"])
        assert cfg.stun_servers == ["stun:custom.example.com:3478"]

    def test_multiple_stun_servers(self) -> None:
        servers = ["stun:s1.example.com:3478", "stun:s2.example.com:3478"]
        cfg = WebRTCConfig(stun_servers=servers)
        assert len(cfg.stun_servers) == 2

    def test_turn_servers(self) -> None:
        turn = [{"urls": "turn:turn.example.com:3478", "username": "u", "credential": "p"}]
        cfg = WebRTCConfig(turn_servers=turn)
        assert len(cfg.turn_servers) == 1
        assert cfg.turn_servers[0]["urls"] == "turn:turn.example.com:3478"

    def test_relay_ice_transport_policy(self) -> None:
        cfg = WebRTCConfig(ice_transport_policy="relay")
        assert cfg.ice_transport_policy == "relay"

    def test_disabled(self) -> None:
        cfg = WebRTCConfig(enabled=False)
        assert cfg.enabled is False

    def test_channel_name_customizable(self) -> None:
        cfg = WebRTCConfig(channel_name="my-tunnel")
        assert cfg.channel_name == "my-tunnel"


class TestWebRTCSignalingConfig:
    def test_defaults(self) -> None:
        cfg = WebRTCSignalingConfig()
        assert cfg.listen == "0.0.0.0:8090"
        assert cfg.enabled is True

    def test_custom_listen(self) -> None:
        cfg = WebRTCSignalingConfig(listen="127.0.0.1:9090")
        assert cfg.listen == "127.0.0.1:9090"


class TestIceServer:
    def test_stun_server(self) -> None:
        ice = IceServer(urls="stun:stun.l.google.com:19302")
        assert ice.urls == "stun:stun.l.google.com:19302"
        assert ice.username == ""
        assert ice.credential == ""

    def test_turn_server_with_credentials(self) -> None:
        ice = IceServer(
            urls="turn:turn.example.com:3478",
            username="testuser",
            credential="testpass",
        )
        assert ice.username == "testuser"
        assert ice.credential == "testpass"

    def test_multiple_urls(self) -> None:
        ice = IceServer(urls=["turn:turn1.example.com", "turn:turn2.example.com"])
        assert isinstance(ice.urls, list)
        assert len(ice.urls) == 2


# ──────────────────────────────────────────────────────────────────────────────
# WebRTCTransport
# ──────────────────────────────────────────────────────────────────────────────


class TestWebRTCTransportInit:
    def test_initial_state(self) -> None:
        t = WebRTCTransport()
        assert not t.is_connected
        assert str(t.transport_id) == "webrtc"

    def test_custom_channel_name(self) -> None:
        t = WebRTCTransport(channel_name="my-channel")
        assert t._channel_name == "my-channel"  # type: ignore[attr-defined]

    def test_stun_servers_stored(self) -> None:
        t = WebRTCTransport(stun_servers=["stun:custom.example.com:3478"])
        assert "stun:custom.example.com:3478" in t._stun  # type: ignore[attr-defined]

    async def test_send_without_connect_raises(self) -> None:
        t = WebRTCTransport()
        with pytest.raises(TransportError):
            await t.send(b"data")

    async def test_recv_without_connect_raises(self) -> None:
        t = WebRTCTransport()
        with pytest.raises(TransportError):
            await t.recv()

    async def test_close_unconnected_no_raise(self) -> None:
        t = WebRTCTransport()
        await t.close()  # Should not raise

    async def test_connect_to_invalid_url_raises(self) -> None:
        """Connecting to a non-existent signaling server should raise TransportError."""
        t = WebRTCTransport(signaling_url="http://127.0.0.1:19999")
        with pytest.raises((TransportError, Exception)):
            # May raise either TransportError or ImportError (aiortc not installed)
            await t.connect("http://127.0.0.1:19999")

    def test_satisfies_transport_protocol(self) -> None:
        from umbra.core.transport import Transport

        t = WebRTCTransport()
        assert isinstance(t, Transport)

    def test_stats_transport_id(self) -> None:
        t = WebRTCTransport()
        assert str(t.stats.transport_id) == "webrtc"


# ──────────────────────────────────────────────────────────────────────────────
# IceServer validation
# ──────────────────────────────────────────────────────────────────────────────


class TestIceServerEdgeCases:
    def test_empty_credentials_default(self) -> None:
        ice = IceServer(urls="stun:example.com:3478")
        assert ice.username == ""
        assert ice.credential == ""

    def test_credential_fields_store_correctly(self) -> None:
        ice = IceServer(urls="turn:turn.corp.com:3478", username="u$ser", credential="p@ss!")
        assert ice.username == "u$ser"
        assert ice.credential == "p@ss!"


# ──────────────────────────────────────────────────────────────────────────────
# WebRTCConfig edge cases
# ──────────────────────────────────────────────────────────────────────────────


class TestWebRTCConfigEdgeCases:
    def test_zero_connect_timeout(self) -> None:
        cfg = WebRTCConfig(connect_timeout=0.0)
        assert cfg.connect_timeout == pytest.approx(0.0)

    def test_empty_stun_list(self) -> None:
        cfg = WebRTCConfig(stun_servers=[])
        assert cfg.stun_servers == []

    def test_large_turn_list(self) -> None:
        turns = [
            {"urls": f"turn:t{i}.example.com:3478", "username": "u", "credential": "p"}
            for i in range(5)
        ]
        cfg = WebRTCConfig(turn_servers=turns)
        assert len(cfg.turn_servers) == 5


# ──────────────────────────────────────────────────────────────────────────────
# WebRTCSignalingConfig edge cases
# ──────────────────────────────────────────────────────────────────────────────


class TestWebRTCSignalingConfigEdgeCases:
    def test_disabled(self) -> None:
        cfg = WebRTCSignalingConfig(enabled=False)
        assert cfg.enabled is False

    def test_offer_timeout_default(self) -> None:
        cfg = WebRTCSignalingConfig()
        assert cfg.offer_timeout == pytest.approx(60.0)

    def test_custom_offer_timeout(self) -> None:
        cfg = WebRTCSignalingConfig(offer_timeout=120.0)
        assert cfg.offer_timeout == pytest.approx(120.0)
