"""Unit tests for server-side components.

Tests:
- AccessControl key allowlist and rate limiting (access.py)
"""

from __future__ import annotations

import os

import pytest

# ─── AccessControl ─────────────────────────────────────────────────────────────


class TestAccessControl:
    def _key(self) -> bytes:
        """Generate a random 32-byte Noise public key."""
        return os.urandom(32)

    def test_open_access_admits_all(self) -> None:
        """When allowed_keys_dir=None, any key is admitted."""
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=None, max_sessions=0)
        key = self._key()
        ac.admit(key)  # should not raise

    def test_allowlist_rejects_unknown(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.errors import AuthError
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=tmp_path, max_sessions=0)  # type: ignore[arg-type]
        with pytest.raises(AuthError, match="Unknown client key"):
            ac.admit(self._key())

    def test_allowlist_permits_allowed(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=tmp_path, max_sessions=0)  # type: ignore[arg-type]
        key = self._key()
        ac.add_key(key)
        ac.admit(key)  # should not raise

    def test_remove_key_revokes_access(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.common.errors import AuthError
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=tmp_path, max_sessions=0)  # type: ignore[arg-type]
        key = self._key()
        ac.add_key(key)
        ac.admit(key)  # OK
        ac.remove_key(key)
        with pytest.raises(AuthError):
            ac.admit(key)

    def test_session_cap_enforced(self) -> None:
        from umbra.common.errors import AuthError
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=None, max_sessions=2)
        key1, key2, key3 = self._key(), self._key(), self._key()
        ac.admit(key1)
        ac.on_session_opened(key1)
        ac.admit(key2)
        ac.on_session_opened(key2)
        with pytest.raises(AuthError, match="Session cap"):
            ac.admit(key3)

    def test_session_cap_releases_after_close(self) -> None:
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=None, max_sessions=1)
        key1, key2 = self._key(), self._key()
        ac.admit(key1)
        ac.on_session_opened(key1)
        ac.on_session_closed(key1)
        ac.admit(key2)  # should not raise now

    def test_stats_tracking(self) -> None:
        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=None, max_sessions=0)
        key = self._key()
        ac.admit(key)
        ac.on_session_opened(key)
        ac.on_session_opened(key)
        ac.on_session_closed(key)
        stats = ac.stats()
        assert len(stats) == 1
        assert stats[0]["total_sessions"] == 2
        assert stats[0]["session_count"] == 1
        assert ac.total_sessions == 1

    def test_fingerprint_key_written_to_disk(self, tmp_path: pytest.TempPathFactory) -> None:
        import pathlib

        from umbra.server.access import AccessControl

        ac = AccessControl(allowed_keys_dir=tmp_path, max_sessions=0)  # type: ignore[arg-type]
        key = self._key()
        ac.add_key(key)
        pub_files = list(pathlib.Path(str(tmp_path)).glob("*.pub"))  # type: ignore[arg-type]
        assert len(pub_files) == 1
        assert pub_files[0].read_bytes() == key


# ─── TransportManager ──────────────────────────────────────────────────────────


class TestTransportManager:
    def _mock_transport(self, tid: str) -> object:
        """Create a minimal mock transport."""
        from umbra.common.types import TransportId

        class MockTransport:
            transport_id = TransportId(tid)
            is_connected = True

        return MockTransport()

    def test_add_and_select(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        t = self._mock_transport("tcp")
        mgr.add(t, priority=0)  # type: ignore[arg-type]

    async def test_select_failover(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        t1 = self._mock_transport("tcp")
        t2 = self._mock_transport("dns")
        mgr.add(t1, priority=0)  # type: ignore[arg-type]
        mgr.add(t2, priority=10)  # type: ignore[arg-type]
        selected = await mgr.select()
        assert str(selected.transport_id) == "tcp"  # type: ignore[union-attr]

    async def test_failover_skips_failed(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportId, TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        t1 = self._mock_transport("tcp")
        t2 = self._mock_transport("dns")
        mgr.add(t1, priority=0)  # type: ignore[arg-type]
        mgr.add(t2, priority=10)  # type: ignore[arg-type]
        # Simulate tcp failing 3 times
        for _ in range(3):
            mgr.mark_failure(TransportId("tcp"))
        selected = await mgr.select()
        assert str(selected.transport_id) == "dns"  # type: ignore[union-attr]

    async def test_no_transports_raises(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.errors import TransportError
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        with pytest.raises(TransportError, match="No transports available"):
            await mgr.select()

    def test_status(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(self._mock_transport("tcp"), priority=0)  # type: ignore[arg-type]
        mgr.add(self._mock_transport("ws"), priority=5)  # type: ignore[arg-type]
        status = mgr.status()
        assert len(status) == 2
        tids = [s["transport_id"] for s in status]
        assert "tcp" in tids
        assert "ws" in tids

    def test_mark_success_resets_failures(self) -> None:
        from umbra.client.transport_manager import TransportHealth, TransportManager
        from umbra.common.types import TransportId, TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        t = self._mock_transport("tcp")
        mgr.add(t, priority=0)  # type: ignore[arg-type]
        mgr.mark_failure(TransportId("tcp"))
        mgr.mark_failure(TransportId("tcp"))
        mgr.mark_success(TransportId("tcp"))
        s = mgr.status()[0]
        assert s["health"] == TransportHealth.HEALTHY.value

    async def test_round_robin_cycles(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.ROUND_ROBIN)
        t1 = self._mock_transport("tcp")
        t2 = self._mock_transport("dns")
        mgr.add(t1, priority=0)  # type: ignore[arg-type]
        mgr.add(t2, priority=1)  # type: ignore[arg-type]

        # Select 4 times — should alternate tcp, dns, tcp, dns
        selections = [str((await mgr.select()).transport_id) for _ in range(4)]
        assert selections == ["tcp", "dns", "tcp", "dns"]

    async def test_lowest_latency_picks_fastest(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.LOWEST_LATENCY)
        t1 = self._mock_transport("slow")
        t2 = self._mock_transport("fast")
        mgr.add(t1, priority=0)  # type: ignore[arg-type]
        mgr.add(t2, priority=1)  # type: ignore[arg-type]

        # Set explicit RTT values on the underlying entries
        mgr._entries[0].rtt_ms = 200.0
        mgr._entries[1].rtt_ms = 10.0

        selected = await mgr.select()
        assert str(selected.transport_id) == "fast"

    def test_remove_transport(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportId, TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(self._mock_transport("tcp"), priority=0)  # type: ignore[arg-type]
        mgr.add(self._mock_transport("dns"), priority=1)  # type: ignore[arg-type]
        assert len(mgr.status()) == 2
        mgr.remove(TransportId("tcp"))
        assert len(mgr.status()) == 1
        assert mgr.status()[0]["transport_id"] == "dns"

    def test_strategy_setter(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        assert mgr.strategy == TransportStrategy.FAILOVER
        mgr.strategy = TransportStrategy.ROUND_ROBIN
        assert mgr.strategy == TransportStrategy.ROUND_ROBIN

    def test_status_includes_connect_count(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(self._mock_transport("tcp"), priority=0)  # type: ignore[arg-type]
        s = mgr.status()[0]
        assert "connect_count" in s
        assert s["connect_count"] == 0

    def test_mark_failure_increments_failure_count(self) -> None:
        from umbra.client.transport_manager import TransportManager
        from umbra.common.types import TransportId, TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(self._mock_transport("tcp"), priority=0)  # type: ignore[arg-type]
        mgr.mark_failure(TransportId("tcp"))
        mgr.mark_failure(TransportId("tcp"))
        s = mgr.status()[0]
        assert s["failure_count"] == 2

    def test_failed_transport_becomes_unavailable_after_three_failures(self) -> None:
        from umbra.client.transport_manager import TransportHealth, TransportManager
        from umbra.common.types import TransportId, TransportStrategy

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(self._mock_transport("tcp"), priority=0)  # type: ignore[arg-type]
        for _ in range(3):
            mgr.mark_failure(TransportId("tcp"))
        s = mgr.status()[0]
        assert s["health"] == TransportHealth.FAILED.value
