"""Unit tests for DNS transport components.

Tests:
- DNS subdomain encoding/decoding (encoding.py)
- DnsConfig validation (config.py)
- DnsServerConfig validation
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
import pytest

# ─── DNS encoding ───────────────────────────────────────────────────────────────


class TestDnsEncoding:
    def test_empty_roundtrip(self) -> None:
        from umbra.transport.dns.encoding import decode_label, encode_label

        assert decode_label(encode_label(b"")) == b""

    def test_single_byte_roundtrip(self) -> None:
        from umbra.transport.dns.encoding import decode_label, encode_label

        for b in range(256):
            raw = bytes([b])
            assert decode_label(encode_label(raw)) == raw

    def test_max_bytes_roundtrip(self) -> None:
        from umbra.transport.dns.encoding import MAX_LABEL_BYTES, decode_label, encode_label

        data = bytes(range(MAX_LABEL_BYTES))
        assert decode_label(encode_label(data)) == data

    def test_label_length_within_dns_limit(self) -> None:
        from umbra.transport.dns.encoding import MAX_LABEL_BYTES, encode_label

        data = bytes(range(MAX_LABEL_BYTES))
        label = encode_label(data)
        assert len(label) <= 63

    def test_label_is_lowercase(self) -> None:
        from umbra.transport.dns.encoding import encode_label

        label = encode_label(b"\xff\xfe\xab\xcd")
        assert label == label.lower()

    def test_label_alphabet(self) -> None:
        """Encoded label must only contain base32hex chars [0-9a-v]."""
        from umbra.transport.dns.encoding import encode_label

        allowed = set("0123456789abcdefghijklmnopqrstuv")
        label = encode_label(b"test label content here 123456!")
        assert set(label) <= allowed

    def test_exceeds_limit_raises(self) -> None:
        from umbra.transport.dns.encoding import MAX_LABEL_BYTES, encode_label

        with pytest.raises(ValueError, match="exceeds limit"):
            encode_label(b"x" * (MAX_LABEL_BYTES + 1))

    def test_fragment_payload_empty(self) -> None:
        from umbra.transport.dns.encoding import decode_label, fragment_payload

        labels = fragment_payload(b"")
        assert len(labels) == 1
        assert decode_label(labels[0]) == b""

    def test_fragment_payload_roundtrip(self) -> None:
        from umbra.transport.dns.encoding import fragment_payload, reassemble_fragments

        for size in [0, 1, 34, 35, 36, 70, 350, 1000]:
            data = bytes(range(256)) * (size // 256) + bytes(range(size % 256))
            labels = fragment_payload(data)
            assert reassemble_fragments(labels) == data

    def test_fragment_label_lengths(self) -> None:
        """Every fragment label must be ≤ 63 chars (DNS label limit)."""
        from umbra.transport.dns.encoding import fragment_payload

        data = bytes(range(256)) * 4
        for label in fragment_payload(data):
            assert len(label) <= 63

    @given(data=st.binary(min_size=0, max_size=2000))
    def test_roundtrip_property(self, data: bytes) -> None:
        from umbra.transport.dns.encoding import fragment_payload, reassemble_fragments

        assert reassemble_fragments(fragment_payload(data)) == data


# ─── DnsConfig ─────────────────────────────────────────────────────────────────


class TestDnsConfig:
    def test_defaults(self) -> None:
        from umbra.transport.dns.config import DnsConfig

        cfg = DnsConfig()
        assert cfg.enabled is True
        assert cfg.resolver == "8.8.8.8"
        assert cfg.port == 53
        assert cfg.poll_interval == pytest.approx(0.2)

    def test_custom_values(self) -> None:
        from umbra.transport.dns.config import DnsConfig

        cfg = DnsConfig(domain="tunnel.example.com", resolver="1.1.1.1", port=5053)
        assert cfg.domain == "tunnel.example.com"
        assert cfg.resolver == "1.1.1.1"
        assert cfg.port == 5053

    def test_server_config_defaults(self) -> None:
        from umbra.transport.dns.config import DnsServerConfig

        cfg = DnsServerConfig()
        assert cfg.listen == "0.0.0.0:5053"
        assert cfg.max_sessions == 256

    def test_dns_config_timeout_fields(self) -> None:
        from umbra.transport.dns.config import DnsConfig

        cfg = DnsConfig()
        assert cfg.connect_timeout == pytest.approx(10.0)
        assert cfg.session_timeout == pytest.approx(300.0)
        assert cfg.max_retries == 3

    def test_dns_server_config_custom(self) -> None:
        from umbra.transport.dns.config import DnsServerConfig

        cfg = DnsServerConfig(
            domain="t.example.com",
            listen="127.0.0.1:5053",
            max_sessions=64,
            session_ttl=120.0,
        )
        assert cfg.domain == "t.example.com"
        assert cfg.listen == "127.0.0.1:5053"
        assert cfg.max_sessions == 64
        assert cfg.session_ttl == pytest.approx(120.0)

    def test_dns_config_disabled(self) -> None:
        from umbra.transport.dns.config import DnsConfig

        cfg = DnsConfig(enabled=False)
        assert cfg.enabled is False

    def test_dns_config_custom_poll_interval(self) -> None:
        from umbra.transport.dns.config import DnsConfig

        cfg = DnsConfig(poll_interval=1.0)
        assert cfg.poll_interval == pytest.approx(1.0)


# ─── DnsTransport initial state ────────────────────────────────────────────────


class TestDnsTransportInit:
    def test_initial_state(self) -> None:
        from umbra.transport.dns.dns import DnsTransport

        t = DnsTransport()
        assert not t.is_connected
        assert str(t.transport_id) == "dns"

    async def test_send_without_connect_raises(self) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.dns.dns import DnsTransport

        t = DnsTransport()
        with pytest.raises(TransportError):
            await t.send(b"data")

    async def test_recv_without_connect_raises(self) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.dns.dns import DnsTransport

        t = DnsTransport()
        with pytest.raises(TransportError):
            await t.recv()

    async def test_close_unconnected_no_raise(self) -> None:
        from umbra.transport.dns.dns import DnsTransport

        t = DnsTransport()
        await t.close()  # Should not raise

    def test_satisfies_transport_protocol(self) -> None:
        from umbra.core.transport import Transport
        from umbra.transport.dns.dns import DnsTransport

        t = DnsTransport()
        assert isinstance(t, Transport)


# ─── WebRTC config ─────────────────────────────────────────────────────────────


class TestWebRTCConfig:
    def test_defaults(self) -> None:
        from umbra.transport.webrtc.config import WebRTCConfig

        cfg = WebRTCConfig()
        assert cfg.channel_name == "umbra"
        assert cfg.connect_timeout == pytest.approx(30.0)
        assert len(cfg.stun_servers) >= 1

    def test_signaling_config_defaults(self) -> None:
        from umbra.transport.webrtc.config import WebRTCSignalingConfig

        cfg = WebRTCSignalingConfig()
        assert cfg.listen == "0.0.0.0:8090"
        assert cfg.offer_timeout == pytest.approx(60.0)
