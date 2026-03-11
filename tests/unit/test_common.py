"""Unit tests for umbra-common."""

from __future__ import annotations

import pytest

# Test-only placeholders — never use in production
_TEST_API_KEY_SECRET = "umbra-test-api-secret-key-DO-NOT-USE"
_TEST_API_KEY_MY_SECRET = "umbra-test-my-secret-key-DO-NOT-USE"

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


# ─── ConfigManager ─────────────────────────────────────────────────────────────


class TestDeepMerge:
    def test_shallow_merge(self) -> None:
        from umbra.common.config import _deep_merge

        result = _deep_merge({"a": 1, "b": 2}, {"b": 3, "c": 4})
        assert result == {"a": 1, "b": 3, "c": 4}

    def test_nested_merge(self) -> None:
        from umbra.common.config import _deep_merge

        base = {"log": {"level": "info", "format": "console"}}
        updates = {"log": {"level": "debug"}}
        result = _deep_merge(base, updates)
        assert result == {"log": {"level": "debug", "format": "console"}}

    def test_non_dict_value_overwrites(self) -> None:
        from umbra.common.config import _deep_merge

        result = _deep_merge({"key": {"nested": 1}}, {"key": "flat"})
        assert result == {"key": "flat"}

    def test_base_unchanged(self) -> None:
        from umbra.common.config import _deep_merge

        base = {"a": 1}
        _deep_merge(base, {"a": 2})
        assert base == {"a": 1}  # original must not be mutated


class TestDiffConfig:
    def test_no_changes(self) -> None:
        from umbra.common.config import _diff_config

        assert _diff_config({"a": 1}, {"a": 1}) == []

    def test_simple_change(self) -> None:
        from umbra.common.config import _diff_config

        changed = _diff_config({"a": 1, "b": 2}, {"a": 1, "b": 3})
        assert changed == ["b"]

    def test_nested_change(self) -> None:
        from umbra.common.config import _diff_config

        changed = _diff_config({"log": {"level": "info"}}, {"log": {"level": "debug"}})
        assert "log.level" in changed

    def test_added_key_detected(self) -> None:
        from umbra.common.config import _diff_config

        changed = _diff_config({}, {"new_key": "x"})
        assert "new_key" in changed

    def test_removed_key_detected(self) -> None:
        from umbra.common.config import _diff_config

        changed = _diff_config({"old_key": "x"}, {})
        assert "old_key" in changed


class TestConfigManager:
    def test_load_nonexistent_returns_defaults(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager(tmp_path / "no_such_file.toml")  # type: ignore[operator]
        cfg = mgr.get()
        assert cfg.general.mode == "client"

    def test_load_valid_toml(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b'[general]\nmode = "server"\n')
        mgr = ConfigManager(p)
        cfg = mgr.get()
        assert cfg.general.mode == "server"

    def test_get_auto_loads_on_first_call(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 42\n")
        mgr = ConfigManager(p)
        # Don't call load() explicitly — get() should auto-load.
        assert mgr.get().server.max_sessions == 42

    def test_path_property(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "custom.toml"  # type: ignore[operator]
        mgr = ConfigManager(p)
        assert mgr.path == p.resolve()  # type: ignore[operator]

    def test_save_roundtrip(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 25\n")
        mgr = ConfigManager(p)
        mgr.load()
        mgr.save()
        # Re-load from disk; value must survive the round-trip.
        mgr2 = ConfigManager(p)
        assert mgr2.get().server.max_sessions == 25

    def test_update_known_section(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 10\n")
        mgr = ConfigManager(p)
        mgr.update("server", {"max_sessions": 99})
        # Value must be written back to disk.
        mgr2 = ConfigManager(p)
        assert mgr2.get().server.max_sessions == 99

    def test_update_unknown_section_raises(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager
        from umbra.common.errors import ConfigError

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"")
        mgr = ConfigManager(p)
        with pytest.raises(ConfigError, match="Unknown config section"):
            mgr.update("no_such_section", {"key": "val"})

    def test_update_validates_data(self, tmp_path: pytest.TempPathFactory) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"")
        mgr = ConfigManager(p)
        with pytest.raises(ValidationError):
            mgr.update("general", {"mode": "invalid_mode_xyz"})

    def test_reload_detects_changes(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 10\n")
        mgr = ConfigManager(p)
        mgr.load()
        # Overwrite file with new value.
        p.write_bytes(b"[server]\nmax_sessions = 50\n")
        changed = mgr.reload()
        assert any("max_sessions" in c for c in changed)
        assert mgr.get().server.max_sessions == 50

    def test_reload_returns_empty_list_when_no_change(
        self, tmp_path: pytest.TempPathFactory
    ) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 10\n")
        mgr = ConfigManager(p)
        mgr.load()
        # Reload without modifying the file.
        changed = mgr.reload()
        assert changed == []

    def test_validate_ok(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b'[general]\nmode = "client"\n')
        mgr = ConfigManager(p)
        ok, errors = mgr.validate()
        assert ok is True
        assert errors == []

    def test_validate_missing_file(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager(tmp_path / "ghost.toml")  # type: ignore[operator]
        ok, errors = mgr.validate()
        assert ok is False
        assert len(errors) > 0

    def test_validate_invalid_values(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b'[general]\nmode = "bad_mode"\n')
        mgr = ConfigManager(p)
        ok, errors = mgr.validate()
        assert ok is False
        assert any("mode" in e for e in errors)

    def test_section_schema_general(self) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager("umbra.toml")
        schema = mgr.section_schema("general")
        assert "properties" in schema
        assert "mode" in schema["properties"]

    def test_section_schema_unknown_returns_empty(self) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager("umbra.toml")
        schema = mgr.section_schema("not_a_real_section")
        assert schema == {}

    def test_update_transport_creates_entry(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"")
        mgr = ConfigManager(p)
        mgr.update_transport("raw-tcp", {"enabled": False})
        mgr2 = ConfigManager(p)
        tcp_cfg = mgr2.get().get_transport_config("raw-tcp")
        assert tcp_cfg.enabled is False


class TestInitGetConfigManager:
    def test_get_before_init_raises(self) -> None:
        import umbra.common.config as _cfg_mod

        # Force the singleton to None temporarily.
        original = _cfg_mod._manager
        _cfg_mod._manager = None
        try:
            from umbra.common.errors import ConfigError

            with pytest.raises(ConfigError, match="not initialized"):
                _cfg_mod.get_config_manager()
        finally:
            _cfg_mod._manager = original

    def test_init_and_get_returns_same_instance(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import get_config_manager, init_config_manager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"")
        mgr = init_config_manager(p)
        assert get_config_manager() is mgr

    def test_init_loads_config(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.config import init_config_manager

        p = tmp_path / "umbra.toml"  # type: ignore[operator]
        p.write_bytes(b"[server]\nmax_sessions = 77\n")
        mgr = init_config_manager(p)
        assert mgr.get().server.max_sessions == 77


# ─── config schema ────────────────────────────────────────────────────────────


class TestConfigSchema:
    """Verify that Pydantic JSON schemas contain descriptions, enums, and bounds."""

    def test_general_mode_is_literal_enum(self) -> None:
        from umbra.common.config import GeneralConfig

        schema = GeneralConfig.model_json_schema()
        mode_def = schema["properties"]["mode"]
        enum_vals = mode_def.get("enum") or []
        assert set(enum_vals) == {"client", "server", "bridge"}

    def test_log_format_is_literal_enum(self) -> None:
        from umbra.common.config import LogConfig

        schema = LogConfig.model_json_schema()
        fmt_def = schema["properties"]["format"]
        enum_vals = fmt_def.get("enum") or []
        assert set(enum_vals) == {"console", "json"}

    def test_general_schema_has_descriptions(self) -> None:
        from umbra.common.config import GeneralConfig

        schema = GeneralConfig.model_json_schema()
        for name in ("mode", "private_key"):
            assert "description" in schema["properties"][name], (
                f"GeneralConfig.{name} missing description in JSON schema"
            )

    def test_client_schema_has_reconnect_bounds(self) -> None:
        from umbra.common.config import ClientConfig

        schema = ClientConfig.model_json_schema()
        rmb = schema["properties"]["reconnect_max_backoff"]
        assert rmb.get("minimum") == 1
        assert rmb.get("maximum") == 3600

    def test_client_schema_reconnect_delay_bounds(self) -> None:
        from umbra.common.config import ClientConfig

        schema = ClientConfig.model_json_schema()
        rbd = schema["properties"]["reconnect_base_delay"]
        assert rbd.get("minimum") == 0.0
        assert rbd.get("maximum") == 60.0

    def test_server_schema_has_max_sessions_bounds(self) -> None:
        from umbra.common.config import ServerConfig

        schema = ServerConfig.model_json_schema()
        ms = schema["properties"]["max_sessions"]
        assert ms.get("minimum") == 1
        assert ms.get("maximum") == 100_000

    def test_server_max_stream_bandwidth_ge_zero(self) -> None:
        from umbra.common.config import ServerConfig

        schema = ServerConfig.model_json_schema()
        msb = schema["properties"]["max_stream_bandwidth"]
        assert msb.get("minimum") == 0

    def test_host_port_pattern_in_client_schema(self) -> None:
        from umbra.common.config import ClientConfig

        schema = ClientConfig.model_json_schema()
        socks = schema["properties"]["socks_listen"]
        assert "pattern" in socks, "socks_listen must expose its HostPort pattern"

    def test_host_port_pattern_in_server_schema(self) -> None:
        from umbra.common.config import ServerConfig

        schema = ServerConfig.model_json_schema()
        listen = schema["properties"]["listen"]
        assert "pattern" in listen, "server.listen must expose its HostPort pattern"

    def test_social_encoding_pattern_in_whatsapp_schema(self) -> None:
        from umbra.common.config import WhatsAppConfig

        schema = WhatsAppConfig.model_json_schema()
        enc = schema["properties"]["encoding"]
        assert "pattern" in enc, "encoding must expose its SocialEncoding pattern"

    def test_rate_limit_pattern_in_whatsapp_schema(self) -> None:
        from umbra.common.config import WhatsAppConfig

        schema = WhatsAppConfig.model_json_schema()
        rl = schema["properties"]["rate_limit"]
        assert "pattern" in rl, "rate_limit must expose its RateLimit pattern"

    def test_social_encoding_pattern_in_twitter_schema(self) -> None:
        from umbra.common.config import TwitterConfig

        schema = TwitterConfig.model_json_schema()
        enc = schema["properties"]["encoding"]
        assert "pattern" in enc

    def test_dns_poll_interval_bounds(self) -> None:
        from umbra.common.config import DnsConfig

        schema = DnsConfig.model_json_schema()
        pi = schema["properties"]["poll_interval"]
        assert pi.get("minimum") == 50
        assert pi.get("maximum") == 10_000

    def test_invalid_host_port_raises_validation_error(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ClientConfig

        with pytest.raises(ValidationError):
            ClientConfig.model_validate({"socks_listen": "not_a_host_port"})

    def test_valid_host_port_passes(self) -> None:
        from umbra.common.config import ClientConfig

        cfg = ClientConfig.model_validate({"socks_listen": "0.0.0.0:1080"})
        assert cfg.socks_listen == "0.0.0.0:1080"

    def test_invalid_encoding_raises_validation_error(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import WhatsAppConfig

        with pytest.raises(ValidationError):
            WhatsAppConfig.model_validate({"encoding": "b64_not_valid"})

    def test_invalid_rate_limit_raises_validation_error(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import TwitterConfig

        with pytest.raises(ValidationError):
            TwitterConfig.model_validate({"rate_limit": "fast"})

    def test_messenger_encoding_validated_by_annotated_type(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import MessengerConfig

        with pytest.raises(ValidationError):
            MessengerConfig.model_validate({"encoding": "invalid"})

    def test_instagram_rate_limit_validated_by_annotated_type(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import InstagramConfig

        with pytest.raises(ValidationError):
            InstagramConfig.model_validate({"rate_limit": "10/year"})

    @pytest.mark.parametrize(
        "model_name,field_count_min",
        [
            ("GeneralConfig", 2),
            ("ClientConfig", 5),
            ("ServerConfig", 4),
            ("ApiConfig", 3),
            ("MetricsConfig", 1),
        ],
    )
    def test_all_core_section_fields_have_descriptions(
        self, model_name: str, field_count_min: int
    ) -> None:
        """Canary: every public field on every core section model has a description."""
        import umbra.common.config as _cfg

        model_cls = getattr(_cfg, model_name)
        schema = model_cls.model_json_schema()
        props = schema.get("properties", {})
        assert len(props) >= field_count_min, f"{model_name} has fewer fields than expected"
        for name, prop in props.items():
            assert "description" in prop, (
                f"{model_name}.{name} is missing a description in the JSON schema"
            )


# ─── cross-field validation ───────────────────────────────────────────────────


class TestCrossFieldValidation:
    """model_validator(mode='after') on UmbraConfig."""

    def test_default_config_passes_cross_field_check(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.general.mode == "client"

    def test_server_mode_with_valid_listen_passes(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.model_validate(
            {
                "general": {"mode": "server"},
                "server": {"listen": "0.0.0.0:9000"},
            }
        )
        assert cfg.general.mode == "server"

    def test_server_mode_with_empty_listen_fails(self) -> None:
        """mode=server with blank listen is rejected (HostPort pattern + cross-field)."""
        from pydantic import ValidationError

        from umbra.common.config import UmbraConfig

        with pytest.raises(ValidationError):
            UmbraConfig.model_validate(
                {
                    "general": {"mode": "server"},
                    "server": {"listen": ""},
                }
            )

    def test_api_non_local_origin_with_api_key_passes(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.model_validate(
            {
                "api": {
                    "enabled": True,
                    "cors_origins": ["https://myapp.example.com"],
                    "api_key": _TEST_API_KEY_SECRET,
                }
            }
        )
        assert cfg.api.api_key == _TEST_API_KEY_SECRET

    def test_api_non_local_origin_without_api_key_fails(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import UmbraConfig

        with pytest.raises(ValidationError, match="api_key"):
            UmbraConfig.model_validate(
                {
                    "api": {
                        "enabled": True,
                        "cors_origins": ["https://myapp.example.com"],
                        "api_key": "",
                    }
                }
            )

    def test_api_localhost_origin_without_api_key_passes(self) -> None:
        """localhost origins are exempt from the api_key requirement."""
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.model_validate(
            {
                "api": {
                    "enabled": True,
                    "cors_origins": ["http://localhost:3000"],
                    "api_key": "",
                }
            }
        )
        assert cfg.api.api_key == ""

    def test_api_disabled_with_non_local_origin_no_key_passes(self) -> None:
        """Disabled API doesn't trigger the api_key requirement."""
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.model_validate(
            {
                "api": {
                    "enabled": False,
                    "cors_origins": ["https://myapp.example.com"],
                    "api_key": "",
                }
            }
        )
        assert cfg.api.enabled is False


class TestEnvOverrides:
    """UMBRA_<SECTION>__<KEY> env vars override TOML values via UmbraSettings."""

    def _make_toml(self, tmp_path: pytest.TempPathFactory, content: str) -> str:
        from pathlib import Path

        p = Path(str(tmp_path)) / "umbra.toml"
        p.write_text(content, encoding="utf-8")
        return str(p)

    def test_flat_key_override(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UMBRA_GENERAL__MODE=bridge overrides general.mode from TOML."""
        from umbra.common.config import ConfigManager

        path = self._make_toml(tmp_path, '[general]\nmode = "client"\n')
        monkeypatch.setenv("UMBRA_GENERAL__MODE", "bridge")
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().general.mode == "bridge"

    def test_nested_key_override(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UMBRA_GENERAL__LOG__LEVEL overrides general.log.level (nested key)."""
        from umbra.common.config import ConfigManager
        from umbra.common.types import LogLevel

        path = self._make_toml(tmp_path, '[general]\n[general.log]\nlevel = "info"\n')
        monkeypatch.setenv("UMBRA_GENERAL__LOG__LEVEL", "debug")
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().general.log.level == LogLevel.DEBUG

    def test_client_socks_listen_override(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UMBRA_CLIENT__SOCKS_LISTEN overrides client.socks_listen."""
        from umbra.common.config import ConfigManager

        path = self._make_toml(tmp_path, '[client]\nsocks_listen = "127.0.0.1:1080"\n')
        monkeypatch.setenv("UMBRA_CLIENT__SOCKS_LISTEN", "0.0.0.0:1080")
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().client.socks_listen == "0.0.0.0:1080"

    def test_api_key_override(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UMBRA_API__API_KEY overrides api.api_key."""
        from umbra.common.config import ConfigManager

        path = self._make_toml(tmp_path, '[api]\napi_key = ""\n')
        monkeypatch.setenv("UMBRA_API__API_KEY", _TEST_API_KEY_MY_SECRET)
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().api.api_key == _TEST_API_KEY_MY_SECRET

    def test_numeric_field_override(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UMBRA_SERVER__MAX_SESSIONS overrides server.max_sessions as integer."""
        from umbra.common.config import ConfigManager

        path = self._make_toml(tmp_path, "[server]\nmax_sessions = 100\n")
        monkeypatch.setenv("UMBRA_SERVER__MAX_SESSIONS", "500")
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().server.max_sessions == 500

    def test_env_wins_over_toml(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Env var takes precedence over the TOML file value."""
        from umbra.common.config import ConfigManager

        path = self._make_toml(tmp_path, '[general]\nprivate_key = "keys/umbra.key"\n')
        monkeypatch.setenv("UMBRA_GENERAL__PRIVATE_KEY", "keys/override.key")
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().general.private_key == "keys/override.key"

    def test_umbra_settings_direct(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """UmbraSettings reads env vars over init kwargs."""
        from umbra.common.settings import UmbraSettings

        monkeypatch.setenv("UMBRA_GENERAL__MODE", "bridge")
        settings = UmbraSettings(general={"mode": "client"})  # type: ignore[arg-type]
        assert settings.general.mode == "bridge"

    def test_from_toml_applies_env(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """UmbraConfig.from_toml applies env var overrides."""
        from umbra.common.config import UmbraConfig

        path = self._make_toml(tmp_path, '[general]\nmode = "client"\n')
        monkeypatch.setenv("UMBRA_GENERAL__MODE", "bridge")
        cfg = UmbraConfig.from_toml(path)
        assert cfg.general.mode == "bridge"

    def test_unset_env_uses_toml_value(
        self, tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """When no env var is set, TOML value is used as-is."""
        from umbra.common.config import ConfigManager

        monkeypatch.delenv("UMBRA_GENERAL__MODE", raising=False)
        path = self._make_toml(
            tmp_path,
            '[general]\nmode = "server"\n[server]\nlisten = "0.0.0.0:9000"\n',
        )
        mgr = ConfigManager(path)
        mgr.load()
        assert mgr.get().general.mode == "server"
