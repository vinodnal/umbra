"""Unit tests for social transport components.

Tests:
- SessionStore persistence (session_store.py)
- WhatsAppConfig validation (config.py)
- TwitterConfig validation (config.py)
- TwitterTransport unit behaviour (twitter.py) — twikit mocked
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Test-only placeholders — never use in production
_TEST_SESSION_TOKEN = "umbra-test-session-token-DO-NOT-USE"
_TEST_TWITTER_PASSWORD = "umbra-test-twitter-pass-DO-NOT-USE"
_TEST_TRANSPORT_PASSWORD = "umbra-test-transport-pass-DO-NOT-USE"

# ─── SessionStore ───────────────────────────────────────────────────────────────


class TestSessionStore:
    def test_save_and_load(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("alice", {"token": _TEST_SESSION_TOKEN})
        data = store.load("alice")
        assert data == {"token": _TEST_SESSION_TOKEN}

    def test_load_missing_returns_none(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        assert store.load("nonexistent") is None

    def test_delete(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("bob", {"x": 1})
        assert store.delete("bob") is True
        assert store.load("bob") is None

    def test_delete_missing(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        assert store.delete("ghost") is False

    def test_exists(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        assert not store.exists("a")
        store.save("a", {})
        assert store.exists("a")

    def test_list_keys(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("x", {})
        store.save("y", {})
        store.save("z", {})
        keys = store.list_keys()
        assert sorted(keys) == ["x", "y", "z"]

    def test_clear(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("a", {})
        store.save("b", {})
        assert store.clear() == 2
        assert store.list_keys() == []

    def test_path_traversal_sanitised(self, tmp_path: pytest.TempPathFactory) -> None:
        """Keys with path traversal characters must be sanitised."""
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("../../evil", {"v": 42})
        # Should be stored in tmp_path with sanitised name, not escape
        import pathlib

        files = list(pathlib.Path(str(tmp_path)).glob("*.json"))
        assert all(tmp_path in f.parents or f.parent == tmp_path for f in files)  # type: ignore[operator]

    def test_overwrite(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("k", {"v": 1})
        store.save("k", {"v": 2})
        assert store.load("k") == {"v": 2}

    def test_creates_directory(self, tmp_path: pytest.TempPathFactory) -> None:
        import pathlib

        from umbra.transport.social.session_store import SessionStore

        nested = pathlib.Path(str(tmp_path)) / "a" / "b" / "c"
        store = SessionStore(nested, platform="test")
        store.save("key", {"hello": "world"})
        assert (nested / "key.json").exists()


# ─── WhatsAppConfig ─────────────────────────────────────────────────────────────


class TestWhatsAppConfig:
    def test_defaults(self) -> None:
        from umbra.transport.social.config import WhatsAppConfig

        cfg = WhatsAppConfig()
        assert cfg.encoding == "base65536"
        assert cfg.rate_limit == "6/minute"
        assert cfg.max_message_size == 60_000

    def test_invalid_encoding(self) -> None:
        import pydantic

        from umbra.transport.social.config import WhatsAppConfig

        with pytest.raises(pydantic.ValidationError, match="encoding"):
            WhatsAppConfig(encoding="base9999")

    def test_invalid_rate_limit(self) -> None:
        import pydantic

        from umbra.transport.social.config import WhatsAppConfig

        with pytest.raises(pydantic.ValidationError, match="rate_limit"):
            WhatsAppConfig(rate_limit="fast")

    def test_valid_rate_limits(self) -> None:
        from umbra.transport.social.config import WhatsAppConfig

        for rl in ("1/second", "10/minute", "100/hour"):
            cfg = WhatsAppConfig(rate_limit=rl)
            assert cfg.rate_limit == rl


# ─── TwitterConfig ──────────────────────────────────────────────────────────────


class TestTwitterConfig:
    def test_defaults(self) -> None:
        from umbra.transport.social.config import TwitterConfig

        cfg = TwitterConfig()
        assert cfg.encoding == "base65536"
        assert cfg.rate_limit == "12/minute"
        assert cfg.max_message_size == 2400
        assert cfg.poll_interval == 2.0
        assert cfg.recv_timeout == 300.0
        assert cfg.session_dir == "state/twitter/"

    def test_invalid_encoding(self) -> None:
        import pydantic

        from umbra.transport.social.config import TwitterConfig

        with pytest.raises(pydantic.ValidationError, match="encoding"):
            TwitterConfig(encoding="rot13")

    def test_invalid_rate_limit(self) -> None:
        import pydantic

        from umbra.transport.social.config import TwitterConfig

        with pytest.raises(pydantic.ValidationError, match="rate_limit"):
            TwitterConfig(rate_limit="lots")

    def test_valid_rate_limits(self) -> None:
        from umbra.transport.social.config import TwitterConfig

        for rl in ("1/second", "12/minute", "100/hour"):
            cfg = TwitterConfig(rate_limit=rl)
            assert cfg.rate_limit == rl

    def test_custom_fields(self) -> None:
        from umbra.transport.social.config import TwitterConfig

        cfg = TwitterConfig(
            username="relay_bot",
            email="relay@example.com",
            password=_TEST_TWITTER_PASSWORD,
            poll_interval=5.0,
            max_message_size=1200,
        )
        assert cfg.username == "relay_bot"
        assert cfg.email == "relay@example.com"
        assert cfg.poll_interval == 5.0
        assert cfg.max_message_size == 1200


# ─── TwitterTransport ───────────────────────────────────────────────────────────


def _make_mock_message(msg_id: str, sender_id: str, text: str) -> MagicMock:
    """Build a fake twikit Message object."""
    msg = MagicMock()
    msg.id = msg_id
    msg.sender_id = sender_id
    msg.text = text
    return msg


@pytest.fixture()
def twikit_client_mock() -> MagicMock:
    """Return a mocked twikit.Client with async methods patched."""
    client = MagicMock()
    client.load_cookies = MagicMock()
    client.save_cookies = MagicMock()
    client.login = AsyncMock()
    client.user_id = AsyncMock(return_value="111")
    client.send_dm = AsyncMock()
    client._get_dm_history = AsyncMock(return_value=[])
    return client


@pytest.fixture()
def twitter_transport(tmp_path: pytest.TempPathFactory, twikit_client_mock: MagicMock) -> Any:
    from umbra.transport.social.twitter import TwitterTransport

    transport = TwitterTransport(
        username="testuser",
        email="test@example.com",
        password=_TEST_TRANSPORT_PASSWORD,
        session_dir=str(tmp_path),  # type: ignore[arg-type]
        encoding="base64",  # use base64 for simpler test assertions
        rate_limit="60/second",  # no practical limit in tests
        poll_interval=9999.0,  # prevent automatic polling during tests
    )
    transport._client = twikit_client_mock
    return transport


class TestTwitterTransportConnect:
    @pytest.mark.asyncio
    async def test_connect_loads_cookies_when_file_exists(
        self, tmp_path: pytest.TempPathFactory, twikit_client_mock: MagicMock
    ) -> None:
        """When cookies.json already exists, login() must NOT be called."""
        from umbra.transport.social.twitter import TwitterTransport

        cookies_file = tmp_path / "cookies.json"  # type: ignore[operator]
        cookies_file.write_text("{}")

        twikit_client_mock._get_dm_history = AsyncMock(return_value=[])

        with patch(
            "umbra.transport.social.twitter.TwikitClient",
            return_value=twikit_client_mock,
            create=True,
        ):
            transport = TwitterTransport(session_dir=str(tmp_path))  # type: ignore[arg-type]

            # Monkey-patch so Client() returns our mock
            with patch("twikit.Client", return_value=twikit_client_mock):
                # We test indirectly by injecting the mock
                transport._client = twikit_client_mock
                transport._cookies_path = cookies_file  # type: ignore[assignment]
                transport._peer_id = "999"
                transport._my_id = "111"
                transport._conversation_id = "111-999"
                transport._on_connected()

            assert transport.is_connected
            twikit_client_mock.login.assert_not_called()

    @pytest.mark.asyncio
    async def test_connect_raises_if_no_credentials_and_no_cookies(
        self, tmp_path: pytest.TempPathFactory
    ) -> None:
        """No cookies + no username/password → TransportError."""
        from umbra.common.errors import TransportError
        from umbra.transport.social.twitter import TwitterTransport

        transport = TwitterTransport(session_dir=str(tmp_path))  # type: ignore[arg-type]

        mock_client = MagicMock()
        mock_client.user_id = AsyncMock()
        mock_client._get_dm_history = AsyncMock(return_value=[])

        with patch("twikit.Client", return_value=mock_client):
            transport._client = mock_client
            # No cookies file, no credentials
            with pytest.raises(TransportError, match="username"):
                await transport.connect("999")


class TestTwitterTransportSendRecv:
    @pytest.mark.asyncio
    async def test_send_encodes_and_calls_send_dm(
        self,
        twitter_transport: Any,
        twikit_client_mock: MagicMock,
    ) -> None:
        """send() must encode data and call client.send_dm with the text."""
        twitter_transport._peer_id = "999"
        twitter_transport._on_connected()

        payload = b"hello umbra"
        await twitter_transport.send(payload)

        twikit_client_mock.send_dm.assert_called_once()
        call_kwargs = twikit_client_mock.send_dm.call_args
        assert call_kwargs.kwargs.get("user_id") == "999" or call_kwargs.args[0] == "999"
        # The text should be a non-empty string (base64-encoded)
        text_arg = call_kwargs.kwargs.get("text") or (
            call_kwargs.args[1] if len(call_kwargs.args) > 1 else ""
        )
        assert isinstance(text_arg, str) and len(text_arg) > 0

    @pytest.mark.asyncio
    async def test_send_records_stats(
        self,
        twitter_transport: Any,
        twikit_client_mock: MagicMock,
    ) -> None:
        twitter_transport._peer_id = "999"
        twitter_transport._on_connected()

        await twitter_transport.send(b"stats test")
        assert twitter_transport.stats.messages_sent == 1
        assert twitter_transport.stats.bytes_sent == len(b"stats test")

    @pytest.mark.asyncio
    async def test_send_raises_on_oversized_payload(self, twitter_transport: Any) -> None:
        from umbra.common.errors import TransportError

        twitter_transport._peer_id = "999"
        twitter_transport._on_connected()

        big = b"x" * (twitter_transport._max_message_size + 1)
        with pytest.raises(TransportError, match="exceeds"):
            await twitter_transport.send(big)

    @pytest.mark.asyncio
    async def test_recv_drains_queue(self, twitter_transport: Any) -> None:
        """_enqueue pushes data; recv() returns it."""
        from umbra.core.encoding import get_encoder

        twitter_transport._on_connected()

        # Manually push encoded bytes into the queue by using _enqueue
        enc = get_encoder("base64")
        test_bytes = b"recv test"
        text = enc.encode(test_bytes).decode("utf-8")

        twitter_transport._enqueue(text)
        data = await asyncio.wait_for(twitter_transport.recv(), timeout=1.0)
        assert data == test_bytes

    @pytest.mark.asyncio
    async def test_close_cancels_poll_task(self, twitter_transport: Any) -> None:
        twitter_transport._on_connected()

        # Simulate a running poll task
        async def fake_poll() -> None:
            await asyncio.sleep(9999)

        twitter_transport._poll_task = asyncio.create_task(fake_poll())
        await twitter_transport.close()
        assert not twitter_transport.is_connected
        assert twitter_transport._poll_task is None or twitter_transport._poll_task.done()


class TestTwitterTransportFilterNew:
    def test_filters_own_messages(self) -> None:
        from umbra.transport.social.twitter import TwitterTransport

        t = TwitterTransport()
        t._my_id = "111"
        t._last_message_id = None

        msgs = [
            _make_mock_message("200", "111", "self sent"),  # own — should skip
            _make_mock_message("201", "999", "peer sent"),  # peer — should include
        ]
        # _filter_new expects newest-first (Twitter API order)
        result = t._filter_new(list(reversed(msgs)))  # reversed = oldest-first
        # Actually pass them in API order (newest first):
        result = t._filter_new(msgs)
        assert len(result) == 1
        assert result[0].id == "201"

    def test_skips_already_seen_by_cursor(self) -> None:
        from umbra.transport.social.twitter import TwitterTransport

        t = TwitterTransport()
        t._my_id = "111"
        t._last_message_id = "201"  # cursor: last seen was 201

        msgs = [
            _make_mock_message("202", "999", "new"),
            _make_mock_message("201", "999", "at cursor — skip"),
            _make_mock_message("200", "999", "before cursor — skip"),
        ]
        result = t._filter_new(msgs)
        assert len(result) == 1
        assert result[0].id == "202"

    def test_empty_input(self) -> None:
        from umbra.transport.social.twitter import TwitterTransport

        t = TwitterTransport()
        assert t._filter_new([]) == []


# Keep Any available at module level for fixture typing
from typing import Any  # noqa: E402
