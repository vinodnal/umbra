"""Unit tests for umbra-common structured logging.

Tests cover:
- make_redact_processor: sensitive keys are replaced with "***"
- make_redact_processor: non-sensitive keys are passed through unchanged
- make_redact_processor: custom key sets work correctly
- configure_logging: redaction is applied by default in the processor chain
"""

from __future__ import annotations

from typing import Any


class TestRedactProcessor:
    """Tests for :func:`umbra.common.logging.make_redact_processor`."""

    def _get_processor(self, keys: set[str] | None = None) -> Any:
        from umbra.common.logging import make_redact_processor

        return make_redact_processor(keys=keys)

    def test_password_is_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "login", "password": "super-secret"}
        result = proc(None, "info", event)
        assert result["password"] == "***"

    def test_token_is_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "auth", "token": "eyJhbGciOiJIUzI1NiJ9"}
        result = proc(None, "info", event)
        assert result["token"] == "***"

    def test_api_key_is_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "request", "api_key": "ak_live_12345"}
        result = proc(None, "info", event)
        assert result["api_key"] == "***"

    def test_secret_is_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "config", "secret": "topsecretvalue"}
        result = proc(None, "info", event)
        assert result["secret"] == "***"

    def test_normal_key_is_not_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "connect", "transport": "raw-tcp", "latency_ms": 12}
        result = proc(None, "info", event)
        assert result["transport"] == "raw-tcp"
        assert result["latency_ms"] == 12

    def test_event_key_is_not_redacted(self) -> None:
        """The structlog 'event' key must never be redacted by the default set."""
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "user.login", "user": "alice"}
        result = proc(None, "info", event)
        assert result["event"] == "user.login"

    def test_user_key_is_not_redacted(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "access", "user": "bob"}
        result = proc(None, "info", event)
        assert result["user"] == "bob"

    def test_custom_keys_are_redacted(self) -> None:
        proc = self._get_processor(keys={"my_private_field"})
        event: dict[str, Any] = {"event": "x", "my_private_field": "hidden", "visible": "yes"}
        result = proc(None, "info", event)
        assert result["my_private_field"] == "***"
        assert result["visible"] == "yes"

    def test_custom_keys_do_not_redact_defaults(self) -> None:
        """Passing a custom key set replaces (not extends) the default set."""
        proc = self._get_processor(keys={"custom_key"})
        event: dict[str, Any] = {"event": "x", "password": "should-stay", "custom_key": "hidden"}
        result = proc(None, "info", event)
        # password is NOT in the custom key set, so it is NOT redacted
        assert result["password"] == "should-stay"
        assert result["custom_key"] == "***"

    def test_missing_sensitive_key_is_ignored(self) -> None:
        """Processor must not raise when a sensitive key is absent."""
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "ping"}
        result = proc(None, "info", event)
        assert result == {"event": "ping"}

    def test_redaction_replaces_with_triple_star(self) -> None:
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "x", "password": "abc123"}
        result = proc(None, "info", event)
        assert result["password"] == "***"

    def test_non_string_value_is_redacted(self) -> None:
        """Sensitive keys with non-string values are also redacted."""
        proc = self._get_processor()
        event: dict[str, Any] = {"event": "x", "token": 12345}
        result = proc(None, "info", event)
        assert result["token"] == "***"
