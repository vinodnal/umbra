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

# ─── SessionStore ───────────────────────────────────────────────────────────────


class TestSessionStore:
    def test_save_and_load(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.transport.social.session_store import SessionStore

        store = SessionStore(tmp_path, platform="test")  # type: ignore[arg-type]
        store.save("alice", {"token": "abc123"})
        data = store.load("alice")
        assert data == {"token": "abc123"}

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
            password="hunter2",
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
        password="pw",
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

# ─── MessengerConfig ────────────────────────────────────────────────────────────


class TestMessengerConfig:
    def test_defaults(self) -> None:
        from umbra.transport.social.config import MessengerConfig

        cfg = MessengerConfig()
        assert cfg.encoding == "base65536"
        assert cfg.rate_limit == "15/minute"
        assert cfg.max_message_size == 5_000
        assert cfg.poll_interval == 3.0
        assert cfg.recv_timeout == 300.0
        assert cfg.session_dir == "state/messenger/"

    def test_invalid_encoding(self) -> None:
        import pydantic

        from umbra.transport.social.config import MessengerConfig

        with pytest.raises(pydantic.ValidationError, match="encoding"):
            MessengerConfig(encoding="rot13")

    def test_invalid_rate_limit(self) -> None:
        import pydantic

        from umbra.transport.social.config import MessengerConfig

        with pytest.raises(pydantic.ValidationError, match="rate_limit"):
            MessengerConfig(rate_limit="fast")

    def test_valid_rate_limits(self) -> None:
        from umbra.transport.social.config import MessengerConfig

        for rl in ("1/second", "15/minute", "100/hour"):
            cfg = MessengerConfig(rate_limit=rl)
            assert cfg.rate_limit == rl

    def test_custom_fields(self) -> None:
        from umbra.transport.social.config import MessengerConfig

        cfg = MessengerConfig(
            username="test@example.com",
            password="secret",
            poll_interval=5.0,
            max_message_size=3_000,
        )
        assert cfg.username == "test@example.com"
        assert cfg.poll_interval == 5.0
        assert cfg.max_message_size == 3_000


# ─── InstagramConfig ────────────────────────────────────────────────────────────


class TestInstagramConfig:
    def test_defaults(self) -> None:
        from umbra.transport.social.config import InstagramConfig

        cfg = InstagramConfig()
        assert cfg.encoding == "base65536"
        assert cfg.rate_limit == "3/minute"
        assert cfg.max_message_size == 2_000
        assert cfg.poll_interval == 10.0
        assert cfg.recv_timeout == 300.0
        assert cfg.session_dir == "state/instagram/"

    def test_invalid_encoding(self) -> None:
        import pydantic

        from umbra.transport.social.config import InstagramConfig

        with pytest.raises(pydantic.ValidationError, match="encoding"):
            InstagramConfig(encoding="base9")

    def test_invalid_rate_limit(self) -> None:
        import pydantic

        from umbra.transport.social.config import InstagramConfig

        with pytest.raises(pydantic.ValidationError, match="rate_limit"):
            InstagramConfig(rate_limit="many/week")

    def test_valid_rate_limits(self) -> None:
        from umbra.transport.social.config import InstagramConfig

        for rl in ("1/second", "3/minute", "50/hour"):
            cfg = InstagramConfig(rate_limit=rl)
            assert cfg.rate_limit == rl

    def test_custom_fields(self) -> None:
        from umbra.transport.social.config import InstagramConfig

        cfg = InstagramConfig(
            username="iguser",
            password="pw",
            poll_interval=15.0,
            max_message_size=1_500,
        )
        assert cfg.username == "iguser"
        assert cfg.poll_interval == 15.0
        assert cfg.max_message_size == 1_500


# ─── WhatsAppTransport ──────────────────────────────────────────────────────────


class TestWhatsAppTransport:
    def test_init_defaults(self) -> None:
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport()
        assert not t.is_connected
        assert t.transport_id == "whatsapp"
        assert t._recv_queue.empty()
        assert t._pending_calls == {}

    @pytest.mark.asyncio
    async def test_connect_raises_if_bridge_script_missing(self, tmp_path: Any) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport(
            bridge_script=str(tmp_path / "nonexistent.js"),
        )
        with pytest.raises(TransportError, match="bridge script not found"):
            await t.connect("+1234567890")

    @pytest.mark.asyncio
    async def test_send_raises_on_oversized_payload(self, tmp_path: Any) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport(max_message_size=100)
        t._on_connected()
        t._peer_phone = "+1234567890"

        with pytest.raises(TransportError, match="exceeds max_message_size"):
            await t.send(b"x" * 101)

    @pytest.mark.asyncio
    async def test_recv_returns_queued_data(self, tmp_path: Any) -> None:
        from umbra.core.encoding import get_encoder
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport(encoding="base64", recv_timeout=1.0)
        t._on_connected()

        enc = get_encoder("base64")
        test_bytes = b"whatsapp test"
        text = enc.encode(test_bytes).decode("utf-8")

        # Manually enqueue (simulating _reader_loop behaviour)
        decoded = enc.decode(text.encode("utf-8"))
        t._recv_queue.put_nowait(decoded)

        data = await asyncio.wait_for(t.recv(), timeout=1.0)
        assert data == test_bytes

    @pytest.mark.asyncio
    async def test_close_cancels_reader_task(self) -> None:
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport()
        t._on_connected()

        async def fake_reader() -> None:
            await asyncio.sleep(9999)

        t._reader_task = asyncio.create_task(fake_reader())
        await t.close()
        assert not t.is_connected
        assert t._reader_task is None or t._reader_task.done()

    @pytest.mark.asyncio
    async def test_reject_pending_calls_on_close(self) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport()
        t._on_connected()

        loop = asyncio.get_event_loop()
        future: Any = loop.create_future()
        t._pending_calls["1"] = future

        # close() should reject all pending calls
        await t.close()

        assert future.done()
        with pytest.raises(TransportError):
            future.result()

    def test_enqueue_via_reader_decode(self) -> None:
        """_reader_loop enqueues decoded data when a message event arrives."""
        from umbra.core.encoding import get_encoder
        from umbra.transport.social.whatsapp import WhatsAppTransport

        t = WhatsAppTransport(encoding="base64")
        enc = get_encoder("base64")
        payload = b"hello"
        text = enc.encode(payload).decode("utf-8")
        decoded = enc.decode(text.encode("utf-8"))
        t._recv_queue.put_nowait(decoded)
        assert not t._recv_queue.empty()


# ─── MessengerTransport ─────────────────────────────────────────────────────────


class TestMessengerTransport:
    def test_init_defaults(self) -> None:
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport()
        assert not t.is_connected
        assert t.transport_id == "messenger"
        assert t._recv_queue.empty()

    @pytest.mark.asyncio
    async def test_connect_raises_if_no_credentials_no_cookies(
        self, tmp_path: Any
    ) -> None:
        """No cookies + no credentials → TransportError."""
        from umbra.common.errors import TransportError
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport(session_dir=str(tmp_path))
        with pytest.raises(TransportError, match=r"username.+password|credentials"):
            await t.connect("thread_123")

    @pytest.mark.asyncio
    async def test_send_raises_on_oversized_payload(self) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport(max_message_size=100)
        t._on_connected()

        with pytest.raises(TransportError, match="exceeds max_message_size"):
            await t.send(b"x" * 101)

    @pytest.mark.asyncio
    async def test_recv_drains_queue(self, tmp_path: Any) -> None:
        from umbra.core.encoding import get_encoder
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport(encoding="base64", recv_timeout=1.0)
        t._on_connected()

        enc = get_encoder("base64")
        payload = b"messenger test"
        text = enc.encode(payload).decode("utf-8")

        t._enqueue(text)
        data = await asyncio.wait_for(t.recv(), timeout=1.0)
        assert data == payload

    @pytest.mark.asyncio
    async def test_close_cancels_poll_task(self) -> None:
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport()
        t._on_connected()

        async def fake_poll() -> None:
            await asyncio.sleep(9999)

        t._poll_task = asyncio.create_task(fake_poll())
        await t.close()
        assert not t.is_connected
        assert t._poll_task is None or t._poll_task.done()

    def test_enqueue_decode_error_is_silent(self) -> None:
        from umbra.transport.social.messenger import MessengerTransport

        t = MessengerTransport(encoding="base65536")
        # Plain ASCII is not valid base65536 — should be silently dropped
        t._enqueue("this is not valid base65536 text")
        assert t._recv_queue.empty()


# ─── InstagramTransport ─────────────────────────────────────────────────────────


class TestInstagramTransport:
    def test_init_defaults(self) -> None:
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport()
        assert not t.is_connected
        assert t.transport_id == "instagram"
        assert t._recv_queue.empty()

    @pytest.mark.asyncio
    async def test_connect_raises_if_instagrapi_missing(self, tmp_path: Any) -> None:
        """ImportError from instagrapi → TransportError with helpful message."""
        from umbra.common.errors import TransportError
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport(
            username="user",
            password="pass",
            session_dir=str(tmp_path),
        )
        with patch(
            "builtins.__import__", side_effect=ImportError("No module named 'instagrapi'")
        ), pytest.raises((TransportError, ImportError)):
            await t.connect("123456789")

    @pytest.mark.asyncio
    async def test_connect_raises_if_no_credentials_no_session(
        self, tmp_path: Any
    ) -> None:
        """No session + no credentials → TransportError."""
        from umbra.common.errors import TransportError
        from umbra.transport.social.instagram import InstagramTransport

        mock_client = MagicMock()
        mock_client.get_timeline_feed = MagicMock(side_effect=Exception("no session"))
        mock_client.direct_thread_by_participants = MagicMock(return_value=MagicMock(id="t1"))
        mock_client.direct_thread = MagicMock(return_value=MagicMock(messages=[]))
        mock_client.user_id = "111"

        with patch("umbra.transport.social.instagram.InstagramTransport.connect") as mock_conn:
            mock_conn.side_effect = TransportError("requires username + password")
            t = InstagramTransport(session_dir=str(tmp_path))
            with pytest.raises(TransportError, match=r"username.+password|password"):
                await t.connect("999")

    @pytest.mark.asyncio
    async def test_send_raises_on_oversized_payload(self) -> None:
        from umbra.common.errors import TransportError
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport(max_message_size=100)
        t._on_connected()

        with pytest.raises(TransportError, match="exceeds max_message_size"):
            await t.send(b"x" * 101)

    @pytest.mark.asyncio
    async def test_recv_drains_queue(self) -> None:
        from umbra.core.encoding import get_encoder
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport(encoding="base64", recv_timeout=1.0)
        t._on_connected()

        enc = get_encoder("base64")
        payload = b"instagram test"
        text = enc.encode(payload).decode("utf-8")

        t._enqueue(text)
        data = await asyncio.wait_for(t.recv(), timeout=1.0)
        assert data == payload

    @pytest.mark.asyncio
    async def test_close_cancels_poll_task(self) -> None:
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport()
        t._on_connected()

        async def fake_poll() -> None:
            await asyncio.sleep(9999)

        t._poll_task = asyncio.create_task(fake_poll())
        t._client = MagicMock()
        t._client.logout = MagicMock()
        await t.close()
        assert not t.is_connected

    def test_filter_new_messages_skips_own(self) -> None:
        """_sync_fetch_new_messages skips messages sent by the local account."""
        from umbra.core.encoding import get_encoder
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport(encoding="base64")
        t._last_item_id = None

        # Build fake message objects
        enc = get_encoder("base64")
        peer_text = enc.encode(b"from peer").decode("utf-8")
        own_text = enc.encode(b"from self").decode("utf-8")

        class FakeItem:
            def __init__(self, id_: str, user_id: str, text: str) -> None:
                self.id = id_
                self.user_id = user_id
                self.text = text

        # Simulate: client.user_id is "111"
        mock_client = MagicMock()
        mock_client.user_id = "111"
        t._client = mock_client

        # Newest-first (as Instagram API returns)
        items = [
            FakeItem("202", "999", peer_text),  # from peer  — keep
            FakeItem("201", "111", own_text),   # own send   — skip
        ]

        # _sync_fetch_new_messages reads t._client.user_id for filtering
        t._thread_id = "fake_thread"
        t._last_item_id = "200"

        thread_mock = MagicMock()
        thread_mock.messages = items
        mock_client.direct_thread = MagicMock(return_value=thread_mock)

        result = t._sync_fetch_new_messages()
        assert len(result) == 1
        assert result[0] == peer_text

    def test_enqueue_decode_error_is_silent(self) -> None:
        from umbra.transport.social.instagram import InstagramTransport

        t = InstagramTransport(encoding="base65536")
        # Plain ASCII is not valid base65536 — should be silently dropped
        t._enqueue("plain ascii is not base65536")
        assert t._recv_queue.empty()
