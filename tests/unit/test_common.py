"""Unit tests for umbra-common."""

from __future__ import annotations

import pytest

# ─── errors ────────────────────────────────────────────────────────────────────


class TestErrors:
    def test_umbra_error_str(self) -> None:
        from umbra.common.errors import UmbraError

        e = UmbraError("something went wrong")
        assert str(e) == "something went wrong"
        assert e.code == "umbra_error"

    def test_umbra_error_to_dict(self) -> None:
        from umbra.common.errors import UmbraError

        e = UmbraError("fail", code="custom_code")
        assert e.to_dict() == {"error": "custom_code", "message": "fail"}

    def test_transport_not_found(self) -> None:
        from umbra.common.errors import TransportNotFoundError

        e = TransportNotFoundError("whatsapp")
        assert "whatsapp" in str(e)
        assert e.code == "transport_not_found"

    def test_rate_limit_error_no_retry(self) -> None:
        from umbra.common.errors import RateLimitError

        e = RateLimitError("whatsapp")
        assert e.retry_after is None
        assert "whatsapp" in str(e)

    def test_rate_limit_error_with_retry(self) -> None:
        from umbra.common.errors import RateLimitError

        e = RateLimitError("whatsapp", retry_after=30.0)
        assert e.retry_after == pytest.approx(30.0)
        assert "30.0s" in str(e)

    def test_unknown_client(self) -> None:
        from umbra.common.errors import UnknownClientError

        e = UnknownClientError("deadbeef12345678")
        assert "deadbeef12345678" in str(e)
        assert e.fingerprint == "deadbeef12345678"

    def test_hierarchy(self) -> None:
        from umbra.common.errors import (
            TransportError,
            TransportNotFoundError,
            UmbraError,
        )

        e = TransportNotFoundError("tcp")
        assert isinstance(e, TransportError)
        assert isinstance(e, UmbraError)
        assert isinstance(e, Exception)


# ─── types ─────────────────────────────────────────────────────────────────────


class TestTypes:
    def test_transport_status_values(self) -> None:
        from umbra.common.types import TransportStatus

        assert TransportStatus.CONNECTED == "connected"
        assert TransportStatus.BANNED == "banned"

    def test_tunnel_state_enum(self) -> None:
        from umbra.common.types import TunnelState

        assert TunnelState.RUNNING == "running"

    def test_tunnel_stats_uptime_none_when_not_started(self) -> None:
        from umbra.common.types import TunnelStats

        stats = TunnelStats()
        assert stats.uptime_seconds is None

    def test_transport_stats_uptime(self) -> None:
        import time

        from umbra.common.types import TransportId, TransportStats

        t = time.time() - 10
        stats = TransportStats(
            transport_id=TransportId("tcp-1"),
            connected_at=t,
        )
        uptime = stats.uptime_seconds
        assert uptime is not None
        assert 9 < uptime < 15


# ─── config ────────────────────────────────────────────────────────────────────


class TestConfig:
    def test_default_config(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.general.mode == "client"
        assert cfg.client.socks_listen == "127.0.0.1:1080"
        assert cfg.server.max_sessions == 100

    def test_config_not_found(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import UmbraConfig
        from umbra.common.errors import ConfigNotFoundError

        with pytest.raises(ConfigNotFoundError):
            UmbraConfig.from_toml(tmp_path / "nonexistent.toml")  # type: ignore[operator]

    def test_from_toml(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import UmbraConfig

        toml_content = b"""
[general]
mode = "server"
[server]
max_sessions = 50
"""
        config_path = tmp_path / "umbra.toml"  # type: ignore[operator]
        config_path.write_bytes(toml_content)
        cfg = UmbraConfig.from_toml(config_path)
        assert cfg.general.mode == "server"
        assert cfg.server.max_sessions == 50

    def test_invalid_mode(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import GeneralConfig

        with pytest.raises(ValidationError):
            GeneralConfig(mode="invalid")

    def test_load_config_or_default_missing_file(self) -> None:
        from umbra.common.config import load_config_or_default

        cfg = load_config_or_default("definitely_not_a_real_file.toml")
        assert cfg.general.mode == "client"

    def test_transport_bucket_exists(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import UmbraConfig

        toml = b"""
[transport.whatsapp]
enabled = true
phone = "+1234567890"
"""
        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(toml)
        cfg = UmbraConfig.from_toml(p)
        wacfg = cfg.get_transport_config("whatsapp")
        assert wacfg.enabled is True

    def test_get_missing_transport_returns_disabled(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.get_transport_config("nonexistent").enabled is False


# ─── utils ─────────────────────────────────────────────────────────────────────


class TestUtils:
    def test_format_bytes_b(self) -> None:
        from umbra.common.utils import format_bytes

        assert format_bytes(500) == "500.0 B"

    def test_format_bytes_kb(self) -> None:
        from umbra.common.utils import format_bytes

        assert format_bytes(1024) == "1.0 KB"

    def test_format_bytes_mb(self) -> None:
        from umbra.common.utils import format_bytes

        assert format_bytes(1_048_576) == "1.0 MB"

    def test_format_duration_seconds(self) -> None:
        from umbra.common.utils import format_duration

        assert format_duration(45) == "45s"

    def test_format_duration_minutes(self) -> None:
        from umbra.common.utils import format_duration

        assert format_duration(65) == "1m 5s"

    def test_format_duration_hours(self) -> None:
        from umbra.common.utils import format_duration

        assert format_duration(3723) == "1h 2m 3s"

    def test_key_fingerprint_length(self) -> None:
        from umbra.common.utils import key_fingerprint

        fp = key_fingerprint(b"\x00" * 32)
        assert len(fp) == 16
        assert all(c in "0123456789abcdef" for c in fp)

    def test_key_fingerprint_different_keys(self) -> None:
        from umbra.common.utils import key_fingerprint

        fp1 = key_fingerprint(b"\x00" * 32)
        fp2 = key_fingerprint(b"\x01" * 32)
        assert fp1 != fp2

    def test_token_bucket_parse_per_minute(self) -> None:
        from umbra.common.utils import TokenBucket

        tb = TokenBucket.from_rate_string("6/minute")
        assert tb._rate == pytest.approx(6 / 60)
        assert tb._burst == 6

    def test_token_bucket_parse_per_second(self) -> None:
        from umbra.common.utils import TokenBucket

        tb = TokenBucket.from_rate_string("10/s")
        assert tb._rate == pytest.approx(10.0)

    def test_token_bucket_invalid_format(self) -> None:
        from umbra.common.utils import TokenBucket

        with pytest.raises(ValueError, match="Invalid rate string"):
            TokenBucket.from_rate_string("6perminute")

    def test_token_bucket_invalid_unit(self) -> None:
        from umbra.common.utils import TokenBucket

        with pytest.raises(ValueError, match="Unknown rate unit"):
            TokenBucket.from_rate_string("6/daily")

    def test_token_bucket_try_acquire(self) -> None:
        from umbra.common.utils import TokenBucket

        tb = TokenBucket(rate=10.0, burst=5)
        # Should be able to acquire burst tokens immediately
        results = [tb.try_acquire() for _ in range(5)]
        assert all(results)
        # Next acquire should fail (no tokens left)
        assert tb.try_acquire() is False

    @pytest.mark.asyncio
    async def test_token_bucket_acquire(self) -> None:
        from umbra.common.utils import TokenBucket

        tb = TokenBucket(rate=1000.0, burst=3)
        # Should be able to acquire 3 tokens near-immediately
        import time

        start = time.monotonic()
        for _ in range(3):
            await tb.acquire()
        assert time.monotonic() - start < 0.1

    @pytest.mark.asyncio
    async def test_retry_async_succeeds(self) -> None:
        from umbra.common.utils import retry_async

        calls = []

        async def fn() -> str:
            calls.append(1)
            return "ok"

        result = await retry_async(fn, max_attempts=3)
        assert result == "ok"
        assert len(calls) == 1

    @pytest.mark.asyncio
    async def test_retry_async_retries_then_succeeds(self) -> None:
        from umbra.common.utils import retry_async

        calls = []

        async def fn() -> str:
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("not yet")
            return "done"

        result = await retry_async(fn, max_attempts=5, base_delay=0.001)
        assert result == "done"
        assert len(calls) == 3

    @pytest.mark.asyncio
    async def test_retry_async_raises_after_max(self) -> None:
        from umbra.common.utils import retry_async

        calls = []

        async def fn() -> None:
            calls.append(1)
            raise RuntimeError("always fails")

        with pytest.raises(RuntimeError, match="always fails"):
            await retry_async(fn, max_attempts=3, base_delay=0.001)
        assert len(calls) == 3

    def test_token_bucket_parse_per_hour(self) -> None:
        from umbra.common.utils import TokenBucket

        tb = TokenBucket.from_rate_string("3600/hour")
        assert tb._rate == pytest.approx(1.0)
        assert tb._burst == 3600

    def test_token_bucket_parse_per_second_variants(self) -> None:
        from umbra.common.utils import TokenBucket

        for unit in ("second", "sec", "seconds"):
            tb = TokenBucket.from_rate_string(f"5/{unit}")
            assert tb._rate == pytest.approx(5.0)

    def test_token_bucket_burst_minimum_one(self) -> None:
        """Burst must be at least 1 even for fractional rates."""
        from umbra.common.utils import TokenBucket

        tb = TokenBucket.from_rate_string("1/hour")
        assert tb._burst >= 1

    @pytest.mark.asyncio
    async def test_retry_async_only_catches_specified_exceptions(self) -> None:
        from umbra.common.utils import retry_async

        calls: list[int] = []

        async def fn() -> None:
            calls.append(1)
            raise TypeError("wrong type")

        with pytest.raises(TypeError):
            await retry_async(fn, max_attempts=5, base_delay=0.001, exceptions=(ValueError,))
        # TypeError is not retried; only one attempt
        assert len(calls) == 1


# ─── Logging ───────────────────────────────────────────────────────────────────


class TestLogging:
    def test_get_logger_returns_bound_logger(self) -> None:
        from umbra.common.logging import get_logger

        log = get_logger("test.module")
        assert log is not None

    def test_configure_logging_console_does_not_raise(self) -> None:
        from umbra.common.logging import configure_logging

        configure_logging(level="info", fmt="console")

    def test_configure_logging_json_does_not_raise(self) -> None:
        from umbra.common.logging import configure_logging

        configure_logging(level="debug", fmt="json")

    def test_configure_logging_unknown_level_defaults_to_info(self) -> None:
        from umbra.common.logging import configure_logging

        # Should not raise with an unknown level
        configure_logging(level="unknown_level", fmt="console")


# ─── Extra error types ─────────────────────────────────────────────────────────


class TestAdditionalErrors:
    def test_crypto_error_code(self) -> None:
        from umbra.common.errors import CryptoError

        e = CryptoError("bad key")
        assert e.code == "crypto_error"
        assert isinstance(e, Exception)

    def test_handshake_error_is_crypto(self) -> None:
        from umbra.common.errors import CryptoError, HandshakeError, UmbraError

        e = HandshakeError("handshake failed")
        assert isinstance(e, CryptoError)
        assert isinstance(e, UmbraError)
        assert e.code == "handshake_failed"

    def test_decryption_error(self) -> None:
        from umbra.common.errors import CryptoError, DecryptionError

        e = DecryptionError("tampered data")
        assert isinstance(e, CryptoError)
        assert e.code == "decryption_failed"

    def test_transport_disconnected_error(self) -> None:
        from umbra.common.errors import TransportDisconnectedError, TransportError

        e = TransportDisconnectedError("no connection")
        assert isinstance(e, TransportError)
        assert e.code == "transport_disconnected"

    def test_transport_timeout_error(self) -> None:
        from umbra.common.errors import TransportError, TransportTimeoutError

        e = TransportTimeoutError("timed out")
        assert isinstance(e, TransportError)
        assert e.code == "transport_timeout"

    def test_auth_error(self) -> None:
        from umbra.common.errors import AuthError, UmbraError

        e = AuthError("not allowed")
        assert isinstance(e, UmbraError)
        assert e.code == "auth_error"

    def test_protocol_error(self) -> None:
        from umbra.common.errors import ProtocolError, UmbraError

        e = ProtocolError("bad frame")
        assert isinstance(e, UmbraError)
        assert e.code == "protocol_error"

    def test_framing_error_is_protocol(self) -> None:
        from umbra.common.errors import FramingError, ProtocolError

        e = FramingError("bad length")
        assert isinstance(e, ProtocolError)
        assert e.code == "framing_error"

    def test_multiplexer_error_is_protocol(self) -> None:
        from umbra.common.errors import MultiplexerError, ProtocolError

        e = MultiplexerError("go away")
        assert isinstance(e, ProtocolError)
        assert e.code == "mux_error"

    def test_config_not_found_error(self) -> None:
        from umbra.common.errors import ConfigError, ConfigNotFoundError

        e = ConfigNotFoundError("/path/to/file")
        assert isinstance(e, ConfigError)
        assert e.code == "config_not_found"
        assert e.path == "/path/to/file"
        assert "/path/to/file" in str(e)

    def test_to_dict_uses_code(self) -> None:
        from umbra.common.errors import HandshakeError

        e = HandshakeError("fail")
        d = e.to_dict()
        assert d["error"] == "handshake_failed"
        assert d["message"] == "fail"

    def test_custom_code_override(self) -> None:
        from umbra.common.errors import UmbraError

        e = UmbraError("oops", code="my_custom_code")
        assert e.code == "my_custom_code"
        assert e.to_dict()["error"] == "my_custom_code"


# ─── Extra types ───────────────────────────────────────────────────────────────


class TestAdditionalTypes:
    def test_transport_status_all_values(self) -> None:
        from umbra.common.types import TransportStatus

        assert TransportStatus.IDLE == "idle"
        assert TransportStatus.CONNECTING == "connecting"
        assert TransportStatus.CONNECTED == "connected"
        assert TransportStatus.DEGRADED == "degraded"
        assert TransportStatus.DISCONNECTED == "disconnected"
        assert TransportStatus.BANNED == "banned"

    def test_log_level_enum(self) -> None:
        from umbra.common.types import LogLevel

        assert LogLevel.TRACE == "trace"
        assert LogLevel.DEBUG == "debug"
        assert LogLevel.INFO == "info"
        assert LogLevel.WARN == "warn"
        assert LogLevel.ERROR == "error"

    def test_tunnel_stats_uptime_with_started_at(self) -> None:
        import time

        from umbra.common.types import TunnelState, TunnelStats

        stats = TunnelStats(state=TunnelState.RUNNING, started_at=time.time() - 5)
        uptime = stats.uptime_seconds
        assert uptime is not None
        assert 4 < uptime < 10

    def test_tunnel_stats_default_state(self) -> None:
        from umbra.common.types import TunnelState, TunnelStats

        stats = TunnelStats()
        assert stats.state == TunnelState.STOPPED
        assert stats.bytes_sent == 0
        assert stats.active_sessions == 0

    def test_stream_info_fields(self) -> None:
        from umbra.common.types import SessionId, StreamId, StreamInfo, TransportId

        info = StreamInfo(
            stream_id=StreamId(1),
            session_id=SessionId("sess-abc"),
            transport_id=TransportId("raw-tcp"),
            destination="example.com:443",
        )
        assert info.destination == "example.com:443"
        assert info.bytes_sent == 0
        assert info.bytes_received == 0

    def test_transport_stats_defaults(self) -> None:
        from umbra.common.types import TransportId, TransportStats, TransportStatus

        stats = TransportStats(transport_id=TransportId("tcp-1"))
        assert stats.status == TransportStatus.IDLE
        assert stats.messages_sent == 0
        assert stats.messages_received == 0
        assert stats.errors == 0
        assert stats.latency_ms is None
        assert stats.uptime_seconds is None

    def test_transport_strategy_values(self) -> None:
        from umbra.common.types import TransportStrategy

        assert TransportStrategy.FAILOVER == "failover"
        assert TransportStrategy.ROUND_ROBIN == "round-robin"
        assert TransportStrategy.LOWEST_LATENCY == "lowest-latency"
