"""Session manager — tracks active client sessions on the server."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING
import time

import anyio

from umbra.common.types import KeyFingerprint, SessionId, TransportId


@dataclass
class Session:
    """One authenticated tunnel session from a client."""

    session_id: SessionId
    client_fingerprint: KeyFingerprint
    transport_id: TransportId
    remote_addr: str
    connected_at: float = field(default_factory=time.time)
    bytes_sent: int = 0
    bytes_received: int = 0
    active_streams: int = 0

    # Set by the connection handler so the session can be cancelled remotely.
    cancel_scope: anyio.CancelScope | None = field(default=None, repr=False, compare=False)

    @property
    def uptime(self) -> float:
        return time.time() - self.connected_at

    async def close(self) -> None:
        """Cancel the session task group, dropping all its streams."""
        if self.cancel_scope is not None:
            self.cancel_scope.cancel()


class SessionManager:
    """In-memory store of all active server sessions."""

    def __init__(self, max_sessions: int = 100) -> None:
        self._max = max_sessions
        self._sessions: dict[SessionId, Session] = {}
        self._seq = 0

    def create(
        self,
        client_fingerprint: KeyFingerprint,
        transport_id: TransportId,
        remote_addr: str,
    ) -> Session:
        """Create and register a new session."""
        if len(self._sessions) >= self._max:
            raise RuntimeError(f"Session limit ({self._max}) reached")
        self._seq += 1
        sid = SessionId(f"s{self._seq:08x}")
        session = Session(
            session_id=sid,
            client_fingerprint=client_fingerprint,
            transport_id=transport_id,
            remote_addr=remote_addr,
        )
        self._sessions[sid] = session
        return session

    def remove(self, session_id: SessionId) -> None:
        self._sessions.pop(session_id, None)

    def get(self, session_id: SessionId) -> Session | None:
        return self._sessions.get(session_id)

    def all(self) -> list[Session]:
        return list(self._sessions.values())

    @property
    def count(self) -> int:
        return len(self._sessions)
