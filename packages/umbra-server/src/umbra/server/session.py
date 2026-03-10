"""Session manager — tracks active client sessions on the server.

Each ``Session`` represents one fully authenticated tunnel connection from a
client.  The ``SessionManager`` enforces the global session cap and provides
facilities for idle-session eviction.

Design notes
------------
* Thread-safety is not a concern here because all access happens on a single
  asyncio event-loop thread (anyio).
* The ``last_active_at`` timestamp is updated by the session owner via
  ``Session.touch()`` so we can distinguish idle sessions from busy ones.
* ``evict_idle()`` is called periodically by the server daemon to reclaim
  resources from sessions whose clients have gone silent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import TYPE_CHECKING

from umbra.common.errors import AuthError
from umbra.common.logging import get_logger
from umbra.common.types import KeyFingerprint, SessionId, TransportId

if TYPE_CHECKING:
    import anyio


log = get_logger(__name__)


@dataclass
class Session:
    """One authenticated tunnel session from a client.

    Attributes:
        session_id:         Unique session identifier assigned by the manager.
        client_fingerprint: Short hex fingerprint of the client Noise public key.
        transport_id:       Transport used to carry this session.
        remote_addr:        TCP peer address string (best-effort).
        connected_at:       Unix timestamp when the session was created.
        last_active_at:     Unix timestamp of the most recent stream activity.
        bytes_sent:         Cumulative bytes forwarded *into* the tunnel (dest → client).
        bytes_received:     Cumulative bytes forwarded *out of* the tunnel (client → dest).
        active_streams:     Number of currently open mux streams for this session.
        cancel_scope:       AnyIO cancel scope that tears down the session task group.
    """

    session_id: SessionId
    client_fingerprint: KeyFingerprint
    transport_id: TransportId
    remote_addr: str
    connected_at: float = field(default_factory=time.time)
    last_active_at: float = field(default_factory=time.time)
    bytes_sent: int = 0
    bytes_received: int = 0
    active_streams: int = 0

    # Assigned by the connection handler so the session can be cancelled remotely.
    cancel_scope: anyio.CancelScope | None = field(default=None, repr=False, compare=False)

    # ─── computed properties ──────────────────────────────────────────────────

    @property
    def uptime(self) -> float:
        """Elapsed seconds since this session was opened."""
        return time.time() - self.connected_at

    @property
    def idle_time(self) -> float:
        """Elapsed seconds since the last stream activity on this session.

        While streams are open (``active_streams > 0``) this value may
        underestimate actual idleness; callers should check ``active_streams``
        before evicting.
        """
        return time.time() - self.last_active_at

    # ─── mutators ────────────────────────────────────────────────────────────

    def touch(self) -> None:
        """Update the last-active timestamp.

        Call this whenever data is relayed on any stream belonging to this
        session so ``idle_time`` stays accurate.
        """
        log.trace(
            "session.touch",
            session_id=str(self.session_id),
            idle_before=round(self.idle_time, 3),
        )
        self.last_active_at = time.time()

    async def close(self) -> None:
        """Cancel the session task group, cleanly closing all its streams.

        Safe to call multiple times — cancels the scope if one is set,
        otherwise is a no-op.
        """
        if self.cancel_scope is not None:
            self.cancel_scope.cancel()


class SessionManager:
    """In-memory store of all active server sessions.

    Enforces a global cap on the number of concurrent sessions and provides an
    idle-session eviction mechanism.

    Usage::

        mgr = SessionManager(max_sessions=100)
        session = mgr.create(
            client_fingerprint=KeyFingerprint("abc123"),
            transport_id=TransportId("raw-tcp"),
            remote_addr="1.2.3.4:5678",
        )
        # … later …
        mgr.remove(session.session_id)
    """

    def __init__(self, max_sessions: int = 100) -> None:
        """
        Args:
            max_sessions: Maximum number of concurrent sessions (0 = unlimited).
        """
        self._max = max_sessions
        self._sessions: dict[SessionId, Session] = {}
        self._seq = 0

    # ─── CRUD ─────────────────────────────────────────────────────────────────

    def create(
        self,
        client_fingerprint: KeyFingerprint,
        transport_id: TransportId,
        remote_addr: str,
    ) -> Session:
        """Create and register a new session.

        Args:
            client_fingerprint: Client Noise public key fingerprint.
            transport_id:       Transport carrying the session.
            remote_addr:        Human-readable remote address string.

        Returns:
            The newly created ``Session`` object.

        Raises:
            AuthError: If ``max_sessions > 0`` and the cap has been reached.
        """
        if self._max > 0 and len(self._sessions) >= self._max:
            raise AuthError(
                f"Session limit ({self._max}) reached — try again later.",
                code="session_limit",
            )
        self._seq += 1
        sid = SessionId(f"s{self._seq:08x}")
        session = Session(
            session_id=sid,
            client_fingerprint=client_fingerprint,
            transport_id=transport_id,
            remote_addr=remote_addr,
        )
        self._sessions[sid] = session
        log.trace(
            "session.created",
            session_id=str(sid),
            client=str(client_fingerprint),
            transport=str(transport_id),
            remote=remote_addr,
            total=len(self._sessions),
        )
        return session

    def remove(self, session_id: SessionId) -> None:
        """Remove a session by ID (no-op if not found)."""
        self._sessions.pop(session_id, None)
        log.trace("session.removed", session_id=str(session_id), total=len(self._sessions))

    def get(self, session_id: SessionId) -> Session | None:
        """Return a session by ID, or ``None`` if not found."""
        return self._sessions.get(session_id)

    def all(self) -> list[Session]:
        """Return a snapshot list of all currently active sessions."""
        return list(self._sessions.values())

    @property
    def count(self) -> int:
        """Number of currently active sessions."""
        return len(self._sessions)

    # ─── eviction ─────────────────────────────────────────────────────────────

    def evict_idle(self, max_idle_seconds: float) -> list[SessionId]:
        """Cancel and remove sessions idle beyond the threshold.

        A session is considered idle only when ``active_streams == 0`` AND
        ``idle_time > max_idle_seconds``.

        Args:
            max_idle_seconds: Idle threshold in seconds.

        Returns:
            List of evicted session IDs.
        """
        evicted: list[SessionId] = []
        log.trace(
            "session.eviction_scan",
            active=len(self._sessions),
            threshold_secs=max_idle_seconds,
        )
        for sid, session in list(self._sessions.items()):
            if session.active_streams == 0 and session.idle_time > max_idle_seconds:
                evicted.append(sid)
                # Cancel the task group; cleanup happens in its finally block.
                if session.cancel_scope is not None:
                    session.cancel_scope.cancel()
        for sid in evicted:
            self._sessions.pop(sid, None)
        return evicted
