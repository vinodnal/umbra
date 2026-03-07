"""Transport Protocol and BaseTransport abstract base.

Every transport (TCP, TLS, WebSocket, WhatsApp, DNS, ...) implements the
``Transport`` Protocol. The tunnel layer only sees the bidirectional byte-stream
interface — it never touches platform-specific code.

Protocol stack reminder (top → bottom):
    App → SOCKS5/HTTP proxy → yamux mux → Noise IK encrypt → frame → transport

Registration happens via Python entry points (group ``umbra.transports``):

    [project.entry-points."umbra.transports"]
    raw-tcp = "umbra.transport.raw.tcp:TcpTransport"
"""

from __future__ import annotations

import abc
import time
from typing import Protocol, runtime_checkable

from umbra.common.errors import TransportDisconnectedError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId, TransportStats, TransportStatus

log = get_logger(__name__)


@runtime_checkable
class Transport(Protocol):
    """Structural interface every Umbra transport must satisfy.

    Implementations may be client-only (``connect``), server-only (``accept``),
    or both.  The protocol is deliberately minimal — all framing, encryption,
    and multiplexing happen above this layer.
    """

    async def connect(self, address: str, **kwargs: object) -> None:
        """Initiate an outbound connection.

        Args:
            address: Transport-specific address string (e.g. "host:port",
                     "wss://host/path", "+1234567890").
        """
        ...

    async def accept(self, **kwargs: object) -> Transport:
        """Wait for and accept an inbound connection.

        Returns a *new* Transport instance representing the accepted connection.
        """
        ...

    async def send(self, data: bytes) -> None:
        """Send raw bytes. Raises ``TransportDisconnectedError`` if not connected."""
        ...

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Receive up to ``max_bytes`` raw bytes.

        Raises:
            TransportDisconnectedError: if the connection is closed.
        Returns:
            bytes: Empty bytes signals clean EOF (connection closed by peer).
        """
        ...

    async def close(self) -> None:
        """Gracefully close the connection, finalising any pending sends."""
        ...

    @property
    def transport_id(self) -> TransportId:
        """Unique identifier for this transport type (e.g. 'raw-tcp', 'whatsapp')."""
        ...

    @property
    def is_connected(self) -> bool:
        """True if the transport is currently in a usable connected state."""
        ...

    @property
    def stats(self) -> TransportStats:
        """Live statistics for this transport connection."""
        ...


class BaseTransport(abc.ABC):
    """Convenience ABC that provides default tracking behaviour.

    Subclass this instead of implementing the Protocol directly to get:
    - ``stats`` attribute (``TransportStats``)
    - ``is_connected`` property backed by ``_status``
    - ``_ensure_connected()`` helper
    - ``close()`` default that updates stats
    """

    def __init__(self, transport_id: TransportId) -> None:
        self._transport_id = transport_id
        self._status = TransportStatus.IDLE
        self._stats = TransportStats(transport_id=transport_id)

    # ── Transport Protocol properties ──────────────────────────────────────────

    @property
    def transport_id(self) -> TransportId:
        return self._transport_id

    @property
    def is_connected(self) -> bool:
        return self._status == TransportStatus.CONNECTED

    @property
    def stats(self) -> TransportStats:
        return self._stats

    # ── Helpers ────────────────────────────────────────────────────────────────

    def _ensure_connected(self) -> None:
        if not self.is_connected:
            raise TransportDisconnectedError(
                f"Transport {self._transport_id!r} is not connected (state: {self._status.value})"
            )

    def _on_connected(self) -> None:
        log.trace("transport.connected", transport_id=str(self._transport_id))
        self._status = TransportStatus.CONNECTED
        self._stats.status = TransportStatus.CONNECTED
        self._stats.connected_at = time.time()

    def _on_disconnected(self) -> None:
        log.trace("transport.disconnected", transport_id=str(self._transport_id))
        self._status = TransportStatus.DISCONNECTED
        self._stats.status = TransportStatus.DISCONNECTED

    def _record_sent(self, n: int) -> None:
        import time as _time

        self._stats.bytes_sent += n
        self._stats.messages_sent += 1
        self._stats.last_activity = _time.monotonic()
        log.trace(
            "transport.bytes_sent",
            transport_id=str(self._transport_id),
            n=n,
            total=self._stats.bytes_sent,
        )

    def _record_received(self, n: int) -> None:
        import time as _time

        self._stats.bytes_received += n
        self._stats.messages_received += 1
        self._stats.last_activity = _time.monotonic()
        log.trace(
            "transport.bytes_received",
            transport_id=str(self._transport_id),
            n=n,
            total=self._stats.bytes_received,
        )

    def _record_error(self) -> None:
        self._stats.errors += 1

    # ── ABC methods — subclasses must implement ─────────────────────────────────

    @abc.abstractmethod
    async def connect(self, address: str, **kwargs: object) -> None: ...

    @abc.abstractmethod
    async def send(self, data: bytes) -> None: ...

    @abc.abstractmethod
    async def recv(self, max_bytes: int = 65535) -> bytes: ...

    async def accept(self, **kwargs: object) -> BaseTransport:
        raise NotImplementedError(f"{type(self).__name__} does not support accept()")

    async def close(self) -> None:
        self._on_disconnected()
