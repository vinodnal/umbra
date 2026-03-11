"""Extensive unit tests for umbra-common config models, ConfigManager, and all
transport config classes.

Coverage targets
----------------
* All nine Pydantic config models: GeneralConfig, ClientConfig, ServerConfig,
  ApiConfig, MetricsConfig and every transport (RawTcpConfig, RawTlsConfig,
  RawWsConfig, WhatsAppConfig, MessengerConfig, InstagramConfig, TwitterConfig,
  WebRTCConfig, DnsConfig).
* UmbraConfig — construction, from_toml, to_toml, save_to_toml, cross-field
  validators, env-var overrides, get_transport_config.
* ConfigManager — load/reload/save, update, update_transport, validate,
  section_schema, transport_schema, singleton helpers.
* Low-level helpers: _deep_merge, _diff_config, _apply_to_tomlkit_doc,
  update_transport_in_toml, generate_sample_toml, load_config_or_default.
"""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from pathlib import Path

# Test-only placeholders — never use in production
_TEST_MESSENGER_PASSWORD = "umbra-test-messenger-pass-DO-NOT-USE"
_TEST_INSTAGRAM_PASSWORD = "umbra-test-instagram-pass-DO-NOT-USE"
_TEST_TWITTER_PASSWORD = "umbra-test-twitter-pass-DO-NOT-USE"
_TEST_API_KEY_SECRET = "umbra-test-api-secret-DO-NOT-USE"
_TEST_API_KEY_SUPERSECRET = "umbra-test-api-supersecret-DO-NOT-USE"
_TEST_API_KEY_MY_SECRET = "umbra-test-my-api-secret-DO-NOT-USE"
_TEST_ENV_API_KEY = "umbra-test-env-api-key-DO-NOT-USE"

# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════


def write_toml(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# GeneralConfig
# ═══════════════════════════════════════════════════════════════════════════════


class TestGeneralConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import GeneralConfig

        g = GeneralConfig()
        assert g.mode == "client"
        assert g.private_key == "keys/umbra.key"
        assert g.log.level == "info"
        assert g.log.format == "console"
        assert g.log.file is None

    def test_server_mode(self) -> None:
        from umbra.common.config import GeneralConfig

        g = GeneralConfig(mode="server")
        assert g.mode == "server"

    def test_bridge_mode(self) -> None:
        from umbra.common.config import GeneralConfig

        g = GeneralConfig(mode="bridge")
        assert g.mode == "bridge"

    def test_invalid_mode(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import GeneralConfig

        with pytest.raises(ValidationError):
            GeneralConfig(mode="proxy")

    def test_log_level_all_valid(self) -> None:
        from umbra.common.config import LogConfig
        from umbra.common.types import LogLevel

        for level in LogLevel:
            lc = LogConfig(level=level)
            assert lc.level == level

    def test_log_level_invalid(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import LogConfig

        with pytest.raises(ValidationError):
            LogConfig(level="verbose")  # type: ignore[arg-type]

    def test_log_format_invalid(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import LogConfig

        with pytest.raises(ValidationError):
            LogConfig(format="xml")  # type: ignore[arg-type]

    def test_log_file_optional(self) -> None:
        from umbra.common.config import LogConfig

        lc = LogConfig(file="/var/log/umbra.log")
        assert lc.file == "/var/log/umbra.log"

    def test_log_file_none(self) -> None:
        from umbra.common.config import LogConfig

        lc = LogConfig(file=None)
        assert lc.file is None

    def test_custom_private_key_path(self) -> None:
        from umbra.common.config import GeneralConfig

        g = GeneralConfig(private_key="/etc/umbra/node.key")
        assert g.private_key == "/etc/umbra/node.key"


# ═══════════════════════════════════════════════════════════════════════════════
# ClientConfig
# ═══════════════════════════════════════════════════════════════════════════════


class TestClientConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import ClientConfig

        c = ClientConfig()
        assert c.socks_listen == "127.0.0.1:1080"
        assert c.http_listen == "127.0.0.1:8080"
        assert c.strategy == "failover"
        assert c.reconnect_base_delay == pytest.approx(1.0)
        assert c.reconnect_max_backoff == 60
        assert c.server_public_key == ""

    def test_http_listen_nullable(self) -> None:
        from umbra.common.config import ClientConfig

        c = ClientConfig(http_listen=None)
        assert c.http_listen is None

    def test_strategy_all_valid(self) -> None:
        from umbra.common.config import ClientConfig
        from umbra.common.types import TransportStrategy

        for strat in TransportStrategy:
            c = ClientConfig(strategy=strat)
            assert c.strategy == strat

    def test_strategy_invalid(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ClientConfig

        with pytest.raises(ValidationError):
            ClientConfig(strategy="random")  # type: ignore[arg-type]

    def test_reconnect_base_delay_zero_invalid(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ClientConfig

        with pytest.raises(ValidationError):
            ClientConfig(reconnect_base_delay=-0.1)

    def test_reconnect_base_delay_zero_valid(self) -> None:
        from umbra.common.config import ClientConfig

        c = ClientConfig(reconnect_base_delay=0.0)
        assert c.reconnect_base_delay == pytest.approx(0.0)

    def test_reconnect_max_backoff_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ClientConfig

        with pytest.raises(ValidationError):
            ClientConfig(reconnect_max_backoff=0)
        with pytest.raises(ValidationError):
            ClientConfig(reconnect_max_backoff=3601)

    def test_socks_listen_format(self) -> None:
        from umbra.common.config import ClientConfig

        c = ClientConfig(socks_listen="0.0.0.0:9999")
        assert c.socks_listen == "0.0.0.0:9999"

    def test_socks_listen_invalid_format(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ClientConfig

        with pytest.raises(ValidationError):
            ClientConfig(socks_listen="localhost_no_port")


# ═══════════════════════════════════════════════════════════════════════════════
# ServerConfig
# ═══════════════════════════════════════════════════════════════════════════════


class TestServerConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import ServerConfig

        s = ServerConfig()
        assert s.listen == "0.0.0.0:9000"
        assert s.allowed_keys_dir == "keys/allowed/"
        assert s.max_sessions == 100
        assert s.max_stream_bandwidth == 0
        assert "1.1.1.1" in s.dns_resolver

    def test_max_sessions_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ServerConfig

        with pytest.raises(ValidationError):
            ServerConfig(max_sessions=0)
        with pytest.raises(ValidationError):
            ServerConfig(max_sessions=100_001)

    def test_max_sessions_min_valid(self) -> None:
        from umbra.common.config import ServerConfig

        s = ServerConfig(max_sessions=1)
        assert s.max_sessions == 1

    def test_max_sessions_max_valid(self) -> None:
        from umbra.common.config import ServerConfig

        s = ServerConfig(max_sessions=100_000)
        assert s.max_sessions == 100_000

    def test_max_stream_bandwidth_zero(self) -> None:
        from umbra.common.config import ServerConfig

        s = ServerConfig(max_stream_bandwidth=0)
        assert s.max_stream_bandwidth == 0  # 0 = unlimited, must be preserved

    def test_max_stream_bandwidth_negative(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import ServerConfig

        with pytest.raises(ValidationError):
            ServerConfig(max_stream_bandwidth=-1)

    def test_custom_listen(self) -> None:
        from umbra.common.config import ServerConfig

        s = ServerConfig(listen="192.168.1.10:443")
        assert s.listen == "192.168.1.10:443"


# ═══════════════════════════════════════════════════════════════════════════════
# ApiConfig
# ═══════════════════════════════════════════════════════════════════════════════


class TestApiConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import ApiConfig

        a = ApiConfig()
        assert a.enabled is True
        assert a.listen == "127.0.0.1:8081"
        assert a.api_key == ""
        assert "localhost" in a.cors_origins[0]

    def test_disabled(self) -> None:
        from umbra.common.config import ApiConfig

        a = ApiConfig(enabled=False)
        assert a.enabled is False

    def test_cors_multiple_origins(self) -> None:
        from umbra.common.config import ApiConfig

        a = ApiConfig(cors_origins=["http://localhost:3000", "https://dash.example.com"])
        assert len(a.cors_origins) == 2


# ═══════════════════════════════════════════════════════════════════════════════
# MetricsConfig
# ═══════════════════════════════════════════════════════════════════════════════


class TestMetricsConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import MetricsConfig

        m = MetricsConfig()
        assert m.enabled is True
        assert m.listen == "127.0.0.1:9100"

    def test_custom_listen(self) -> None:
        from umbra.common.config import MetricsConfig

        m = MetricsConfig(listen="127.0.0.1:9101")
        assert m.listen == "127.0.0.1:9101"


# ═══════════════════════════════════════════════════════════════════════════════
# Transport configs
# ═══════════════════════════════════════════════════════════════════════════════


class TestRawTcpConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import RawTcpConfig

        t = RawTcpConfig()
        assert t.enabled is True
        assert t.address == ""

    def test_address_set(self) -> None:
        from umbra.common.config import RawTcpConfig

        t = RawTcpConfig(address="relay.example.com:9000")
        assert t.address == "relay.example.com:9000"

    def test_disabled(self) -> None:
        from umbra.common.config import RawTcpConfig

        t = RawTcpConfig(enabled=False)
        assert t.enabled is False


class TestRawTlsConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import RawTlsConfig

        t = RawTlsConfig()
        assert t.enabled is True
        assert t.sni is None
        assert t.ca_cert is None
        assert t.verify is True
        assert "h2" in t.alpn

    def test_sni_override(self) -> None:
        from umbra.common.config import RawTlsConfig

        t = RawTlsConfig(sni="cdn.example.com")
        assert t.sni == "cdn.example.com"

    def test_verify_false(self) -> None:
        from umbra.common.config import RawTlsConfig

        t = RawTlsConfig(verify=False)
        assert t.verify is False

    def test_ca_cert_path(self) -> None:
        from umbra.common.config import RawTlsConfig

        t = RawTlsConfig(ca_cert="/etc/ssl/certs/ca.pem")
        assert t.ca_cert == "/etc/ssl/certs/ca.pem"

    def test_alpn_custom(self) -> None:
        from umbra.common.config import RawTlsConfig

        t = RawTlsConfig(alpn=["http/1.1"])
        assert t.alpn == ["http/1.1"]


class TestRawWsConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import RawWsConfig

        t = RawWsConfig()
        assert t.enabled is True
        assert t.address == ""
        assert t.headers == {}

    def test_headers(self) -> None:
        from umbra.common.config import RawWsConfig

        t = RawWsConfig(headers={"Host": "cdn.example.com"})
        assert t.headers["Host"] == "cdn.example.com"

    def test_wss_address(self) -> None:
        from umbra.common.config import RawWsConfig

        t = RawWsConfig(address="wss://relay.example.com/umbra")
        assert t.address.startswith("wss://")


class TestWhatsAppConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import WhatsAppConfig

        t = WhatsAppConfig()
        assert t.enabled is True
        assert t.phone == ""
        assert t.session_dir == "state/whatsapp/"
        assert t.encoding == "base65536"
        assert t.rate_limit == "6/minute"
        assert t.max_message_size == 60_000
        assert t.bridge_node_path == "node"
        assert t.bridge_timeout == pytest.approx(30.0)

    def test_phone_set(self) -> None:
        from umbra.common.config import WhatsAppConfig

        t = WhatsAppConfig(phone="+12025551234")
        assert t.phone == "+12025551234"

    def test_encoding_variants(self) -> None:
        from umbra.common.config import WhatsAppConfig

        for enc in ("base65536", "base2048", "base64", "file_attachment"):
            t = WhatsAppConfig(encoding=enc)
            assert t.encoding == enc

    def test_encoding_invalid(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import WhatsAppConfig

        with pytest.raises(ValidationError):
            WhatsAppConfig(encoding="base32")  # type: ignore[arg-type]

    def test_max_message_size_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import WhatsAppConfig

        with pytest.raises(ValidationError):
            WhatsAppConfig(max_message_size=0)
        with pytest.raises(ValidationError):
            WhatsAppConfig(max_message_size=500_001)

    def test_bridge_timeout_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import WhatsAppConfig

        with pytest.raises(ValidationError):
            WhatsAppConfig(bridge_timeout=0.5)
        with pytest.raises(ValidationError):
            WhatsAppConfig(bridge_timeout=301.0)

    def test_rate_limit_invalid_format(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import WhatsAppConfig

        with pytest.raises(ValidationError):
            WhatsAppConfig(rate_limit="fast")  # type: ignore[arg-type]

    def test_rate_limit_valid_formats(self) -> None:
        from umbra.common.config import WhatsAppConfig

        for rl in ("6/minute", "100/hour", "10/second"):
            t = WhatsAppConfig(rate_limit=rl)
            assert t.rate_limit == rl


class TestMessengerConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import MessengerConfig

        t = MessengerConfig()
        assert t.enabled is True
        assert t.username == ""
        assert t.password == ""
        assert t.session_dir == "state/messenger/"
        assert t.encoding == "base65536"
        assert t.rate_limit == "15/minute"

    def test_credentials_set(self) -> None:
        from umbra.common.config import MessengerConfig

        t = MessengerConfig(username="user@example.com", password=_TEST_MESSENGER_PASSWORD)
        assert t.username == "user@example.com"
        assert t.password == _TEST_MESSENGER_PASSWORD


class TestInstagramConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import InstagramConfig

        t = InstagramConfig()
        assert t.enabled is True
        assert t.username == ""
        assert t.password == ""
        assert t.session_dir == "state/instagram/"
        assert t.encoding == "base65536"
        assert t.rate_limit == "3/minute"

    def test_credentials_set(self) -> None:
        from umbra.common.config import InstagramConfig

        t = InstagramConfig(username="iguser", password=_TEST_INSTAGRAM_PASSWORD)
        assert t.username == "iguser"


class TestTwitterConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import TwitterConfig

        t = TwitterConfig()
        assert t.enabled is True
        assert t.username == ""
        assert t.email == ""
        assert t.password == ""
        assert t.address == ""
        assert t.session_dir == "state/twitter/"
        assert t.encoding == "base65536"
        assert t.rate_limit == "12/minute"
        assert t.poll_interval == pytest.approx(2.0)
        assert t.max_message_size == 2400
        assert t.recv_timeout == pytest.approx(300.0)

    def test_poll_interval_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import TwitterConfig

        with pytest.raises(ValidationError):
            TwitterConfig(poll_interval=0.4)
        with pytest.raises(ValidationError):
            TwitterConfig(poll_interval=61.0)

    def test_max_message_size_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import TwitterConfig

        with pytest.raises(ValidationError):
            TwitterConfig(max_message_size=0)
        with pytest.raises(ValidationError):
            TwitterConfig(max_message_size=10_001)

    def test_recv_timeout_minimum(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import TwitterConfig

        with pytest.raises(ValidationError):
            TwitterConfig(recv_timeout=0.9)

    def test_credentials_set(self) -> None:
        from umbra.common.config import TwitterConfig

        t = TwitterConfig(
            username="twituser",
            email="tw@example.com",
            password=_TEST_TWITTER_PASSWORD,
            address="123456789",
        )
        assert t.username == "twituser"
        assert t.address == "123456789"


class TestWebRTCConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import WebRTCConfig

        t = WebRTCConfig()
        assert t.enabled is True
        assert t.signaling_url == ""
        assert len(t.stun_servers) == 1
        assert "stun.l.google.com" in t.stun_servers[0]
        assert t.turn_servers == []

    def test_custom_stun(self) -> None:
        from umbra.common.config import WebRTCConfig

        t = WebRTCConfig(stun_servers=["stun:custom.stun:3478"])
        assert "custom.stun" in t.stun_servers[0]

    def test_turn_servers(self) -> None:
        from umbra.common.config import WebRTCConfig

        turn: list[dict[str, Any]] = [
            {"urls": "turn:turn.example.com:3478", "username": "u", "credential": "p"}
        ]
        t = WebRTCConfig(turn_servers=turn)
        assert len(t.turn_servers) == 1
        assert t.turn_servers[0]["urls"] == "turn:turn.example.com:3478"


class TestDnsConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import DnsConfig

        t = DnsConfig()
        assert t.enabled is True
        assert t.domain == ""
        assert t.dns_listen == "0.0.0.0:53"
        assert t.resolver == "8.8.8.8"
        assert t.poll_interval == 200

    def test_poll_interval_bounds(self) -> None:
        from pydantic import ValidationError

        from umbra.common.config import DnsConfig

        with pytest.raises(ValidationError):
            DnsConfig(poll_interval=49)
        with pytest.raises(ValidationError):
            DnsConfig(poll_interval=10_001)

    def test_poll_interval_min_valid(self) -> None:
        from umbra.common.config import DnsConfig

        t = DnsConfig(poll_interval=50)
        assert t.poll_interval == 50

    def test_domain_set(self) -> None:
        from umbra.common.config import DnsConfig

        t = DnsConfig(domain="tunnel.example.com")
        assert t.domain == "tunnel.example.com"

    def test_resolver_set(self) -> None:
        from umbra.common.config import DnsConfig

        t = DnsConfig(resolver="1.1.1.1")
        assert t.resolver == "1.1.1.1"


# ═══════════════════════════════════════════════════════════════════════════════
# BaseTransportConfig — extra= allow, model_dump, disabled base
# ═══════════════════════════════════════════════════════════════════════════════


class TestBaseTransportConfig:
    def test_defaults(self) -> None:
        from umbra.common.config import BaseTransportConfig

        b = BaseTransportConfig()
        assert b.enabled is True

    def test_extra_fields_allowed(self) -> None:
        from umbra.common.config import BaseTransportConfig

        b = BaseTransportConfig(enabled=False, custom_field="hello")  # type: ignore[call-arg]
        assert b.enabled is False

    def test_model_dump_includes_enabled(self) -> None:
        from umbra.common.config import BaseTransportConfig

        b = BaseTransportConfig(enabled=False)
        d = b.model_dump()
        assert d["enabled"] is False


# ═══════════════════════════════════════════════════════════════════════════════
# UmbraConfig — construction, cross-field validators, transport discovery
# ═══════════════════════════════════════════════════════════════════════════════


class TestUmbraConfig:
    def test_default(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.general.mode == "client"
        assert cfg.transport == {}

    def test_cross_field_server_empty_listen(self) -> None:
        """Server mode with empty listen raises ValidationError.

        HostPort pattern validation fires before the cross-field validator,
        but the result is the same: the config is rejected.
        """
        from pydantic import ValidationError

        from umbra.common.config import GeneralConfig, ServerConfig, UmbraConfig

        with pytest.raises(ValidationError):
            UmbraConfig(
                general=GeneralConfig(mode="server"),
                server=ServerConfig(listen=""),
            )

    def test_cross_field_api_exposed_without_key(self) -> None:
        """API exposed to non-localhost origin without api_key raises."""
        from pydantic import ValidationError

        from umbra.common.config import ApiConfig, UmbraConfig

        with pytest.raises(ValidationError, match=r"api\.api_key"):
            UmbraConfig(
                api=ApiConfig(
                    enabled=True,
                    cors_origins=["https://external.example.com"],
                    api_key="",
                )
            )

    def test_cross_field_api_exposed_with_key_ok(self) -> None:
        from umbra.common.config import ApiConfig, UmbraConfig

        cfg = UmbraConfig(
            api=ApiConfig(
                cors_origins=["https://external.example.com"],
                api_key=_TEST_API_KEY_SECRET,
            )
        )
        assert cfg.api.api_key == _TEST_API_KEY_SECRET

    def test_cross_field_api_disabled_no_key_ok(self) -> None:
        from umbra.common.config import ApiConfig, UmbraConfig

        cfg = UmbraConfig(
            api=ApiConfig(
                enabled=False,
                cors_origins=["https://external.example.com"],
                api_key="",
            )
        )
        assert cfg.api.enabled is False

    def test_get_transport_config_present(self) -> None:
        from umbra.common.config import RawTcpConfig, UmbraConfig

        cfg = UmbraConfig()
        cfg.transport["raw-tcp"] = RawTcpConfig(address="127.0.0.1:9000")
        tc = cfg.get_transport_config("raw-tcp")
        assert tc.enabled is True

    def test_get_transport_config_missing_returns_disabled(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.get_transport_config("ghost").enabled is False

    def test_from_toml_all_sections(self, tmp_path: Path) -> None:
        from umbra.common.config import UmbraConfig

        write_toml(
            tmp_path / "umbra.toml",
            f"""
[general]
mode = "server"
private_key = "keys/srv.key"

[general.log]
level = "debug"
format = "json"
file = "/var/log/umbra.log"

[server]
listen = "0.0.0.0:443"
allowed_keys_dir = "keys/allowed/"
max_sessions = 42
max_stream_bandwidth = 1048576
dns_resolver = "https://dns.google/dns-query"

[api]
enabled = true
listen = "127.0.0.1:8081"
api_key = "{_TEST_API_KEY_SUPERSECRET}"
cors_origins = ["http://localhost:3000"]

[metrics]
enabled = false
listen = "127.0.0.1:9100"

[transport.raw-tcp]
enabled = true
address = "10.0.0.1:9000"

[transport.raw-tls]
enabled = false
address = "relay.example.com:443"
sni = "cdn.example.com"
alpn = ["h2"]
verify = true

[transport.dns]
enabled = false
domain = "tunnel.example.com"
resolver = "1.1.1.1"
poll_interval = 500
""",
        )
        cfg = UmbraConfig.from_toml(tmp_path / "umbra.toml")
        assert cfg.general.mode == "server"
        assert cfg.general.log.level == "debug"
        assert cfg.general.log.format == "json"
        assert cfg.general.log.file == "/var/log/umbra.log"
        assert cfg.server.max_sessions == 42
        assert cfg.server.max_stream_bandwidth == 1_048_576
        assert cfg.server.dns_resolver == "https://dns.google/dns-query"
        assert cfg.api.api_key == _TEST_API_KEY_SUPERSECRET
        assert cfg.metrics.enabled is False
        assert cfg.transport["raw-tcp"].enabled is True
        assert cfg.transport["dns"].domain == "tunnel.example.com"  # type: ignore[union-attr]

    def test_from_toml_transport_typed(self, tmp_path: Path) -> None:
        """Transports loaded from TOML come back as BaseTransportConfig with
        extra fields (because UmbraSettings uses dict[str, BaseTransportConfig]).
        Field access still works via pydantic's extra='allow' attribute proxy.
        """
        from umbra.common.config import UmbraConfig

        write_toml(
            tmp_path / "umbra.toml",
            """
[transport.raw-tls]
enabled = false
sni = "fronted.example.com"
""",
        )
        cfg = UmbraConfig.from_toml(tmp_path / "umbra.toml")
        tls = cfg.transport["raw-tls"]
        assert tls.enabled is False
        # sni stored in model_extra due to extra='allow' on BaseTransportConfig
        assert tls.sni == "fronted.example.com"  # type: ignore[union-attr]

    def test_from_toml_unknown_transport_uses_base(self, tmp_path: Path) -> None:
        from umbra.common.config import BaseTransportConfig, UmbraConfig

        write_toml(
            tmp_path / "umbra.toml",
            """
[transport.custom-proto]
enabled = true
some_field = "value"
""",
        )
        cfg = UmbraConfig.from_toml(tmp_path / "umbra.toml")
        t = cfg.transport["custom-proto"]
        assert isinstance(t, BaseTransportConfig)
        assert t.enabled is True

    def test_config_not_found_raises(self, tmp_path: Path) -> None:
        from umbra.common.config import UmbraConfig
        from umbra.common.errors import ConfigNotFoundError

        with pytest.raises(ConfigNotFoundError):
            UmbraConfig.from_toml(tmp_path / "missing.toml")


# ═══════════════════════════════════════════════════════════════════════════════
# to_toml — roundtrip and None-safety
# ═══════════════════════════════════════════════════════════════════════════════


class TestToToml:
    def _roundtrip(self, cfg: Any) -> Any:
        from umbra.common.config import UmbraConfig

        toml_str = cfg.to_toml()
        # Must be valid TOML
        data = tomllib.loads(toml_str)
        # Must reload cleanly
        from pathlib import Path
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".toml", delete=False) as f:
            p = Path(f.name)
        try:
            p.write_text(toml_str, encoding="utf-8")
            reloaded = UmbraConfig.from_toml(p)
        finally:
            p.unlink(missing_ok=True)
        return reloaded, data

    def test_roundtrip_defaults(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        reloaded, _ = self._roundtrip(cfg)
        assert reloaded.general.mode == cfg.general.mode
        assert reloaded.server.max_sessions == cfg.server.max_sessions

    def test_http_listen_none_excluded(self) -> None:
        from umbra.common.config import ClientConfig, UmbraConfig

        cfg = UmbraConfig(client=ClientConfig(http_listen=None))
        _, data = self._roundtrip(cfg)
        assert "http_listen" not in data.get("client", {})

    def test_http_listen_set_included(self) -> None:
        from umbra.common.config import ClientConfig, UmbraConfig

        cfg = UmbraConfig(client=ClientConfig(http_listen="127.0.0.1:8080"))
        _, data = self._roundtrip(cfg)
        assert data["client"]["http_listen"] == "127.0.0.1:8080"

    def test_log_file_none_excluded(self) -> None:
        from umbra.common.config import UmbraConfig

        cfg = UmbraConfig.default()
        assert cfg.general.log.file is None
        _, data = self._roundtrip(cfg)
        assert "file" not in data["general"]["log"]

    def test_log_file_set_included(self) -> None:
        from umbra.common.config import GeneralConfig, LogConfig, UmbraConfig

        cfg = UmbraConfig(general=GeneralConfig(log=LogConfig(file="/tmp/umbra.log")))
        _, data = self._roundtrip(cfg)
        assert data["general"]["log"]["file"] == "/tmp/umbra.log"

    def test_api_key_empty_excluded(self) -> None:
        from umbra.common.config import ApiConfig, UmbraConfig

        cfg = UmbraConfig(api=ApiConfig(api_key=""))
        _, data = self._roundtrip(cfg)
        assert "api_key" not in data.get("api", {})

    def test_api_key_set_included(self) -> None:
        from umbra.common.config import ApiConfig, UmbraConfig

        cfg = UmbraConfig(
            api=ApiConfig(
                api_key=_TEST_API_KEY_MY_SECRET,
                cors_origins=["http://localhost:3000"],
            )
        )
        _, data = self._roundtrip(cfg)
        assert data["api"]["api_key"] == _TEST_API_KEY_MY_SECRET

    def test_transport_none_fields_excluded(self) -> None:
        """Optional None fields in transport configs must not reach tomli_w."""
        from umbra.common.config import RawTlsConfig, UmbraConfig

        cfg = UmbraConfig()
        cfg.transport["raw-tls"] = RawTlsConfig(sni=None, ca_cert=None)
        _, data = self._roundtrip(cfg)
        tls_data = data["transport"]["raw-tls"]
        assert "sni" not in tls_data
        assert "ca_cert" not in tls_data

    def test_transport_sni_set_survives_roundtrip(self) -> None:
        from umbra.common.config import RawTlsConfig, UmbraConfig

        cfg = UmbraConfig()
        cfg.transport["raw-tls"] = RawTlsConfig(sni="cdn.example.com")
        reloaded, _ = self._roundtrip(cfg)
        tls = reloaded.transport["raw-tls"]
        assert tls.sni == "cdn.example.com"  # type: ignore[union-attr]

    def test_all_transports_roundtrip(self, tmp_path: Path) -> None:
        """Every transport model must survive a to_toml → from_toml cycle."""
        from umbra.common.config import (
            DnsConfig,
            InstagramConfig,
            MessengerConfig,
            RawTcpConfig,
            RawTlsConfig,
            RawWsConfig,
            TwitterConfig,
            UmbraConfig,
            WebRTCConfig,
            WhatsAppConfig,
        )

        cfg = UmbraConfig()
        cfg.transport["raw-tcp"] = RawTcpConfig(address="1.2.3.4:9000")
        cfg.transport["raw-tls"] = RawTlsConfig(address="1.2.3.4:443", sni="cdn.example.com")
        cfg.transport["raw-ws"] = RawWsConfig(address="wss://1.2.3.4/ws")
        cfg.transport["whatsapp"] = WhatsAppConfig(phone="+1234567890", enabled=False)
        cfg.transport["messenger"] = MessengerConfig(username="u", password="p", enabled=False)
        cfg.transport["instagram"] = InstagramConfig(username="i", password="p", enabled=False)
        cfg.transport["twitter"] = TwitterConfig(username="t", address="999", enabled=False)
        cfg.transport["webrtc"] = WebRTCConfig(signaling_url="ws://sig:9000", enabled=False)
        cfg.transport["dns"] = DnsConfig(domain="tunnel.example.com", enabled=False)

        toml_str = cfg.to_toml()
        p = tmp_path / "out.toml"
        p.write_text(toml_str, encoding="utf-8")
        reloaded = UmbraConfig.from_toml(p)

        assert reloaded.transport["raw-tcp"].address == "1.2.3.4:9000"  # type: ignore[union-attr]
        assert reloaded.transport["raw-tls"].sni == "cdn.example.com"  # type: ignore[union-attr]
        assert reloaded.transport["whatsapp"].phone == "+1234567890"  # type: ignore[union-attr]
        assert reloaded.transport["twitter"].address == "999"  # type: ignore[union-attr]
        assert reloaded.transport["dns"].domain == "tunnel.example.com"  # type: ignore[union-attr]


# ═══════════════════════════════════════════════════════════════════════════════
# save_to_toml — comment preservation via tomlkit
# ═══════════════════════════════════════════════════════════════════════════════


class TestSaveToToml:
    def test_creates_file_when_absent(self, tmp_path: Path) -> None:
        from umbra.common.config import UmbraConfig

        p = tmp_path / "new.toml"
        UmbraConfig.default().save_to_toml(p)
        assert p.exists()
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert data["general"]["mode"] == "client"

    def test_preserves_comments(self, tmp_path: Path) -> None:
        from umbra.common.config import UmbraConfig

        original = '# my comment\n[general]\nmode = "client"\nprivate_key = "keys/umbra.key"\n'
        p = tmp_path / "umbra.toml"
        p.write_text(original, encoding="utf-8")

        cfg = UmbraConfig.from_toml(p)
        cfg.general.mode = "server"  # type: ignore[assignment]
        cfg.save_to_toml(p)

        result = p.read_text(encoding="utf-8")
        assert "# my comment" in result
        assert "server" in result

    def test_updates_existing_value(self, tmp_path: Path) -> None:
        from umbra.common.config import UmbraConfig

        p = tmp_path / "umbra.toml"
        UmbraConfig.default().save_to_toml(p)
        cfg2 = UmbraConfig.from_toml(p)
        cfg2.server.max_sessions = 77  # type: ignore[assignment]
        cfg2.save_to_toml(p)
        reloaded = UmbraConfig.from_toml(p)
        assert reloaded.server.max_sessions == 77

    def test_none_field_deleted_not_null(self, tmp_path: Path) -> None:
        """http_listen=None must not produce a TOML null — key must be absent."""
        from umbra.common.config import ClientConfig, UmbraConfig

        cfg = UmbraConfig(client=ClientConfig(http_listen=None))
        p = tmp_path / "cfg.toml"
        cfg.save_to_toml(p)
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert "http_listen" not in data.get("client", {})


# ═══════════════════════════════════════════════════════════════════════════════
# update_transport_in_toml — tomlkit helper
# ═══════════════════════════════════════════════════════════════════════════════


class TestUpdateTransportInToml:
    def test_creates_missing_file(self, tmp_path: Path) -> None:
        from umbra.common.config import update_transport_in_toml

        p = tmp_path / "umbra.toml"
        update_transport_in_toml(p, "raw-tcp", {"enabled": True, "address": "1.2.3.4:9000"})
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert data["transport"]["raw-tcp"]["address"] == "1.2.3.4:9000"

    def test_updates_existing_section(self, tmp_path: Path) -> None:
        from umbra.common.config import update_transport_in_toml

        p = tmp_path / "umbra.toml"
        p.write_text('[transport.raw-tcp]\nenabled = true\naddress = "old:9000"\n')
        update_transport_in_toml(p, "raw-tcp", {"address": "new:9000"})
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert data["transport"]["raw-tcp"]["address"] == "new:9000"

    def test_preserves_other_sections(self, tmp_path: Path) -> None:
        from umbra.common.config import update_transport_in_toml

        p = tmp_path / "umbra.toml"
        p.write_text('[general]\nmode = "server"\n\n[transport.raw-tcp]\nenabled = true\n')
        update_transport_in_toml(p, "raw-tcp", {"enabled": False})
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert data["general"]["mode"] == "server"
        assert data["transport"]["raw-tcp"]["enabled"] is False

    def test_none_value_removes_key(self, tmp_path: Path) -> None:
        """Passing None for a field must remove the key (not write TOML null)."""
        from umbra.common.config import update_transport_in_toml

        p = tmp_path / "umbra.toml"
        p.write_text('[transport.raw-tls]\nenabled = true\nsni = "cdn.example.com"\n')
        update_transport_in_toml(p, "raw-tls", {"sni": None})
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        assert "sni" not in data["transport"]["raw-tls"]

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        from umbra.common.config import update_transport_in_toml

        p = tmp_path / "subdir" / "deep" / "umbra.toml"
        update_transport_in_toml(p, "dns", {"enabled": False})
        assert p.exists()


# ═══════════════════════════════════════════════════════════════════════════════
# _apply_to_tomlkit_doc — None deletion, nested merge
# ═══════════════════════════════════════════════════════════════════════════════


class TestApplyToTomlkitDoc:
    def _load_doc(self, text: str) -> Any:
        import tomlkit

        return tomlkit.loads(text)

    def test_sets_simple_value(self) -> None:
        from umbra.common.config import _apply_to_tomlkit_doc

        doc = self._load_doc("[a]\nx = 1\n")
        _apply_to_tomlkit_doc(doc, {"a": {"x": 99}})
        assert doc["a"]["x"] == 99

    def test_none_removes_key(self) -> None:
        from umbra.common.config import _apply_to_tomlkit_doc

        doc = self._load_doc("[a]\nx = 1\ny = 2\n")
        _apply_to_tomlkit_doc(doc["a"], {"x": None})
        assert "x" not in doc["a"]
        assert doc["a"]["y"] == 2

    def test_none_absent_key_is_noop(self) -> None:
        from umbra.common.config import _apply_to_tomlkit_doc

        doc = self._load_doc("[a]\nx = 1\n")
        # Setting a non-existent key to None must not raise
        _apply_to_tomlkit_doc(doc["a"], {"z": None})
        assert "z" not in doc["a"]

    def test_nested_dict_recurses(self) -> None:
        from umbra.common.config import _apply_to_tomlkit_doc

        doc = self._load_doc("[a]\n[a.b]\nc = 1\n")
        _apply_to_tomlkit_doc(doc, {"a": {"b": {"c": 42}}})
        assert doc["a"]["b"]["c"] == 42

    def test_new_key_added(self) -> None:
        from umbra.common.config import _apply_to_tomlkit_doc

        doc = self._load_doc("[a]\nx = 1\n")
        _apply_to_tomlkit_doc(doc["a"], {"new_key": "hello"})
        assert doc["a"]["new_key"] == "hello"


# ═══════════════════════════════════════════════════════════════════════════════
# _deep_merge and _diff_config helpers
# ═══════════════════════════════════════════════════════════════════════════════


class TestDeepMerge:
    def test_shallow_merge(self) -> None:
        from umbra.common.config import _deep_merge

        result = _deep_merge({"a": 1, "b": 2}, {"b": 99, "c": 3})
        assert result == {"a": 1, "b": 99, "c": 3}

    def test_deep_merge_nested(self) -> None:
        from umbra.common.config import _deep_merge

        base = {"a": {"x": 1, "y": 2}}
        updates = {"a": {"y": 99, "z": 3}}
        result = _deep_merge(base, updates)
        assert result["a"] == {"x": 1, "y": 99, "z": 3}

    def test_does_not_mutate_base(self) -> None:
        from umbra.common.config import _deep_merge

        base: dict[str, Any] = {"a": {"x": 1}}
        _deep_merge(base, {"a": {"x": 2}})
        assert base["a"]["x"] == 1

    def test_overwrite_non_dict_with_dict(self) -> None:
        from umbra.common.config import _deep_merge

        result = _deep_merge({"a": 1}, {"a": {"nested": True}})
        assert result["a"] == {"nested": True}

    def test_empty_updates(self) -> None:
        from umbra.common.config import _deep_merge

        base = {"a": 1}
        assert _deep_merge(base, {}) == {"a": 1}

    def test_none_value_overrides(self) -> None:
        from umbra.common.config import _deep_merge

        result = _deep_merge({"a": "value"}, {"a": None})
        assert result["a"] is None


class TestDiffConfig:
    def test_no_diff(self) -> None:
        from umbra.common.config import _diff_config

        assert _diff_config({"a": 1}, {"a": 1}) == []

    def test_top_level_diff(self) -> None:
        from umbra.common.config import _diff_config

        result = _diff_config({"a": 1, "b": 2}, {"a": 1, "b": 99})
        assert "b" in result

    def test_nested_diff(self) -> None:
        from umbra.common.config import _diff_config

        old = {"general": {"mode": "client", "log": {"level": "info"}}}
        new = {"general": {"mode": "client", "log": {"level": "debug"}}}
        result = _diff_config(old, new)
        assert "general.log.level" in result

    def test_added_key(self) -> None:
        from umbra.common.config import _diff_config

        result = _diff_config({"a": 1}, {"a": 1, "b": 2})
        assert "b" in result

    def test_removed_key(self) -> None:
        from umbra.common.config import _diff_config

        result = _diff_config({"a": 1, "b": 2}, {"a": 1})
        assert "b" in result

    def test_unchanged_returns_empty(self) -> None:
        from umbra.common.config import _diff_config

        d: dict[str, Any] = {"x": {"y": {"z": 42}}}
        assert _diff_config(d, d.copy()) == []


# ═══════════════════════════════════════════════════════════════════════════════
# ConfigManager
# ═══════════════════════════════════════════════════════════════════════════════


class TestConfigManager:
    def test_load_missing_file_gives_defaults(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager(tmp_path / "nowhere.toml")
        mgr.load()
        assert mgr.get().general.mode == "client"

    def test_load_existing_file(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "umbra.toml", '[general]\nmode = "server"\n')
        mgr = ConfigManager(p).load()
        assert mgr.get().general.mode == "server"

    def test_get_auto_loads(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "server"\n')
        mgr = ConfigManager(p)
        assert mgr.get().general.mode == "server"

    def test_save_creates_file(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "out.toml"
        mgr = ConfigManager(p)
        mgr.load()
        mgr.save()
        assert p.exists()

    def test_reload_detects_change(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "client"\n')
        mgr = ConfigManager(p).load()
        # mutate on disk
        write_toml(p, '[general]\nmode = "server"\n')
        changed = mgr.reload()
        assert "general.mode" in changed
        assert mgr.get().general.mode == "server"

    def test_reload_no_change_returns_empty(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "client"\n')
        mgr = ConfigManager(p).load()
        assert mgr.reload() == []

    def test_update_section(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", "[server]\nmax_sessions = 10\n")
        mgr = ConfigManager(p).load()
        mgr.update("server", {"max_sessions": 99})
        reloaded = ConfigManager(p).load().get()
        assert reloaded.server.max_sessions == 99

    def test_update_nested_key(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(
            tmp_path / "u.toml", '[general]\nmode = "client"\n[general.log]\nlevel = "info"\n'
        )
        mgr = ConfigManager(p).load()
        mgr.update("general", {"log": {"level": "debug"}})
        assert mgr.get().general.log.level == "debug"
        reloaded = ConfigManager(p).load().get()
        assert reloaded.general.log.level == "debug"

    def test_update_unknown_section_raises(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager
        from umbra.common.errors import ConfigError

        mgr = ConfigManager(tmp_path / "u.toml").load()
        with pytest.raises(ConfigError, match="Unknown config section"):
            mgr.update("nonexistent", {"k": "v"})

    def test_update_transport(self, tmp_path: Path) -> None:
        """update_transport merges and saves; in-memory uses typed model class,
        but after a fresh reload the transport comes back as BaseTransportConfig
        with address accessible as an extra field.
        """
        from umbra.common.config import ConfigManager, RawTcpConfig

        p = write_toml(
            tmp_path / "u.toml", '[transport.raw-tcp]\nenabled = true\naddress = "old:9000"\n'
        )
        mgr = ConfigManager(p).load()
        mgr.update_transport("raw-tcp", {"address": "new:9000"})
        # In-memory: typed model (update_transport uses get_transport_config_class)
        in_mem = mgr.get().transport["raw-tcp"]
        assert isinstance(in_mem, RawTcpConfig)
        assert in_mem.address == "new:9000"
        # Persisted: verify address is written to file and readable
        tc = ConfigManager(p).load().get().transport["raw-tcp"]
        assert tc.address == "new:9000"  # type: ignore[union-attr]

    def test_update_transport_new_entry(self, tmp_path: Path) -> None:
        """update_transport creates a new transport entry, persists it, and the
        domain field is readable after reload (via BaseTransportConfig extra fields).
        """
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "server"\n')
        mgr = ConfigManager(p).load()
        mgr.update_transport("dns", {"domain": "tunnel.example.com", "enabled": False})
        # Verify in-memory value
        in_mem = mgr.get().transport["dns"]
        assert in_mem.domain == "tunnel.example.com"  # type: ignore[union-attr]
        assert in_mem.enabled is False
        # Verify persisted value
        tc = ConfigManager(p).load().get().transport["dns"]
        assert tc.domain == "tunnel.example.com"  # type: ignore[union-attr]

    def test_validate_valid_file(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "client"\n')
        mgr = ConfigManager(p)
        ok, errors = mgr.validate()
        assert ok is True
        assert errors == []

    def test_validate_invalid_file(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "not_a_real_mode"\n')
        mgr = ConfigManager(p)
        ok, errors = mgr.validate()
        assert ok is False
        assert len(errors) > 0

    def test_validate_missing_file(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager(tmp_path / "no.toml")
        ok, errors = mgr.validate()
        assert ok is False
        assert any("not found" in e.lower() for e in errors)

    def test_section_schema_general(self) -> None:
        from umbra.common.config import ConfigManager

        mgr = ConfigManager()
        schema = mgr.section_schema("general")
        assert "properties" in schema
        assert "mode" in schema["properties"]

    def test_section_schema_unknown_returns_empty(self) -> None:
        from umbra.common.config import ConfigManager

        assert ConfigManager().section_schema("ghost") == {}

    def test_transport_schema_raw_tcp(self) -> None:
        from umbra.common.config import ConfigManager

        schema = ConfigManager().transport_schema("raw-tcp")
        assert "properties" in schema
        assert "address" in schema["properties"]

    def test_transport_schema_whatsapp(self) -> None:
        from umbra.common.config import ConfigManager

        schema = ConfigManager().transport_schema("whatsapp")
        props = schema["properties"]
        assert "phone" in props
        assert "encoding" in props
        assert "rate_limit" in props

    def test_transport_schema_twitter(self) -> None:
        from umbra.common.config import ConfigManager

        schema = ConfigManager().transport_schema("twitter")
        props = schema["properties"]
        assert "username" in props
        assert "poll_interval" in props
        assert "recv_timeout" in props

    def test_transport_schema_dns(self) -> None:
        """DNS transport schema is provided by the umbra-transport-dns entry
        point; that class has domain, resolver, port, poll_interval etc.
        """
        from umbra.common.config import ConfigManager

        schema = ConfigManager().transport_schema("dns")
        props = schema["properties"]
        assert "domain" in props
        assert "resolver" in props
        assert "poll_interval" in props

    def test_transport_schema_webrtc(self) -> None:
        from umbra.common.config import ConfigManager

        schema = ConfigManager().transport_schema("webrtc")
        props = schema["properties"]
        assert "signaling_url" in props
        assert "stun_servers" in props

    def test_path_property(self, tmp_path: Path) -> None:
        from umbra.common.config import ConfigManager

        p = tmp_path / "u.toml"
        mgr = ConfigManager(p)
        assert mgr.path == p.resolve()


# ═══════════════════════════════════════════════════════════════════════════════
# Singleton helpers
# ═══════════════════════════════════════════════════════════════════════════════


class TestSingletonHelpers:
    def test_get_config_manager_raises_when_not_init(self) -> None:
        import umbra.common.config as _mod
        from umbra.common.errors import ConfigError

        # Reset the module-level singleton to simulate a fresh process
        original = _mod._manager
        try:
            _mod._manager = None
            with pytest.raises(ConfigError, match="not initialized"):
                _mod.get_config_manager()
        finally:
            _mod._manager = original

    def test_init_and_get_returns_manager(self, tmp_path: Path) -> None:
        import umbra.common.config as _mod

        original = _mod._manager
        try:
            p = write_toml(tmp_path / "u.toml", '[general]\nmode = "server"\n')
            mgr = _mod.init_config_manager(p)
            assert _mod.get_config_manager() is mgr
            assert mgr.get().general.mode == "server"
        finally:
            _mod._manager = original

    def test_load_config_or_default_existing(self, tmp_path: Path) -> None:
        from umbra.common.config import load_config_or_default

        p = write_toml(tmp_path / "u.toml", '[general]\nmode = "server"\n')
        cfg = load_config_or_default(p)
        assert cfg.general.mode == "server"

    def test_load_config_or_default_missing(self) -> None:
        from umbra.common.config import load_config_or_default

        cfg = load_config_or_default("absolutely_not_a_real_file.toml")
        assert cfg.general.mode == "client"

    def test_load_config_or_default_invalid_toml(self, tmp_path: Path) -> None:
        from umbra.common.config import load_config_or_default

        p = tmp_path / "bad.toml"
        p.write_bytes(b"[[[invalid toml")
        cfg = load_config_or_default(p)
        assert cfg.general.mode == "client"


# ═══════════════════════════════════════════════════════════════════════════════
# Environment overrides
# ═══════════════════════════════════════════════════════════════════════════════


class TestEnvOverrides:
    def test_general_log_level_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from umbra.common.config import UmbraConfig

        monkeypatch.setenv("UMBRA_GENERAL__LOG__LEVEL", "error")
        p = write_toml(
            tmp_path / "u.toml", '[general]\nmode = "client"\n[general.log]\nlevel = "info"\n'
        )
        cfg = UmbraConfig.from_toml(p)
        assert cfg.general.log.level == "error"

    def test_api_key_override(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.common.config import UmbraConfig

        monkeypatch.setenv("UMBRA_API__API_KEY", _TEST_ENV_API_KEY)
        p = write_toml(tmp_path / "u.toml", '[api]\nenabled = true\napi_key = ""\n')
        cfg = UmbraConfig.from_toml(p)
        assert cfg.api.api_key == _TEST_ENV_API_KEY

    def test_server_max_sessions_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from umbra.common.config import UmbraConfig

        monkeypatch.setenv("UMBRA_SERVER__MAX_SESSIONS", "42")
        p = write_toml(tmp_path / "u.toml", "[server]\nmax_sessions = 100\n")
        cfg = UmbraConfig.from_toml(p)
        assert cfg.server.max_sessions == 42


# ═══════════════════════════════════════════════════════════════════════════════
# generate_sample_toml and get_transport_config_class
# ═══════════════════════════════════════════════════════════════════════════════


class TestMisc:
    def test_generate_sample_toml_is_valid(self) -> None:
        from umbra.common.config import generate_sample_toml

        text = generate_sample_toml()
        assert isinstance(text, str)
        assert len(text) > 0
        # Must contain at least the [general] section header
        assert "[general]" in text

    def test_get_transport_config_class_known(self) -> None:
        from umbra.common.config import (
            DnsConfig,
            InstagramConfig,
            MessengerConfig,
            RawTcpConfig,
            RawTlsConfig,
            RawWsConfig,
            TwitterConfig,
            WebRTCConfig,
            WhatsAppConfig,
            get_transport_config_class,
        )

        mapping = {
            "raw-tcp": RawTcpConfig,
            "raw-tls": RawTlsConfig,
            "raw-ws": RawWsConfig,
            "whatsapp": WhatsAppConfig,
            "messenger": MessengerConfig,
            "instagram": InstagramConfig,
            "twitter": TwitterConfig,
            "webrtc": WebRTCConfig,
            "dns": DnsConfig,
        }
        for name, cls in mapping.items():
            assert get_transport_config_class(name) is cls, f"Failed for {name}"

    def test_get_transport_config_class_unknown_falls_back(self) -> None:
        from umbra.common.config import BaseTransportConfig, get_transport_config_class

        assert get_transport_config_class("unknown-proto") is BaseTransportConfig

    def test_config_manager_get_transport_config_class(self) -> None:
        from umbra.common.config import ConfigManager, WhatsAppConfig

        mgr = ConfigManager()
        assert mgr.get_transport_config_class("whatsapp") is WhatsAppConfig

    def test_dev_configs_load_and_validate(self) -> None:
        """Both committed dev configs must parse cleanly."""
        from pathlib import Path

        from umbra.common.config import UmbraConfig

        root = Path(__file__).parents[2]
        for name in ("dev-server.toml", "dev-client.toml"):
            p = root / "config" / name
            if p.exists():
                cfg = UmbraConfig.from_toml(p)
                transport_names = list(cfg.transport.keys())
                # All 9 transports should be present in the dev configs
                for t in (
                    "raw-tcp",
                    "raw-tls",
                    "raw-ws",
                    "whatsapp",
                    "messenger",
                    "instagram",
                    "twitter",
                    "dns",
                    "webrtc",
                ):
                    assert t in transport_names, f"{name} missing transport {t!r}"

    def test_dev_server_mode(self) -> None:
        from pathlib import Path

        from umbra.common.config import UmbraConfig

        p = Path(__file__).parents[2] / "config" / "dev-server.toml"
        if p.exists():
            cfg = UmbraConfig.from_toml(p)
            assert cfg.general.mode == "server"

    def test_dev_client_mode(self) -> None:
        from pathlib import Path

        from umbra.common.config import UmbraConfig

        p = Path(__file__).parents[2] / "config" / "dev-client.toml"
        if p.exists():
            cfg = UmbraConfig.from_toml(p)
            assert cfg.general.mode == "client"

    def test_dev_configs_no_port_conflict(self) -> None:
        """Server and client dev configs must not bind the same API or metrics port."""
        from pathlib import Path

        from umbra.common.config import UmbraConfig

        root = Path(__file__).parents[2]
        sp = root / "config" / "dev-server.toml"
        cp = root / "config" / "dev-client.toml"
        if sp.exists() and cp.exists():
            scfg = UmbraConfig.from_toml(sp)
            ccfg = UmbraConfig.from_toml(cp)
            assert scfg.api.listen != ccfg.api.listen, "API ports must not clash"
            assert scfg.metrics.listen != ccfg.metrics.listen, "Metrics ports must not clash"
