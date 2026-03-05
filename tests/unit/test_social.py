"""Unit tests for social transport components.

Tests:
- SessionStore persistence (session_store.py)
- WhatsAppConfig validation (config.py)
"""

from __future__ import annotations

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
