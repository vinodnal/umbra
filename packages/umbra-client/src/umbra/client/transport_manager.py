"""Client transport manager — multi-transport failover and round-robin.

The ``TransportManager`` holds a prioritised list of transport instances and
applies a selection strategy:

- **failover** (default): Use the first healthy transport.  Move to the next
  only when the active one fails.
- **round-robin**: Spread connections evenly across all healthy transports.
- **lowest-latency**: Always pick the transport with the lowest measured RTT.

Health is determined by periodic probe tasks; unhealthy transports are
retried after an exponential backoff.
"""

from __future__ import annotations

# NOTE: anyio is the project standard for async primitives.
# asyncio is avoided unless required by third-party libraries.
# Use anyio.Lock for async lock management.
from dataclasses import dataclass
from enum import StrEnum
import time
from typing import TYPE_CHECKING, Any

import anyio

from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId, TransportStrategy

if TYPE_CHECKING:
    from umbra.core.transport import Transport

log = get_logger(__name__)

_BASE_RETRY_DELAY = 2.0  # seconds
_MAX_RETRY_DELAY = 120.0  # seconds
_PROBE_INTERVAL = 30.0  # seconds between health probes
_PROBE_TIMEOUT = 5.0  # seconds per probe


class TransportHealth(StrEnum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass
class TransportEntry:
    transport: Transport
    priority: int = 0  # Lower = higher priority
    health: TransportHealth = TransportHealth.UNKNOWN
    last_failure: float = 0.0
    failure_count: int = 0
    retry_delay: float = _BASE_RETRY_DELAY
    rtt_ms: float = float("inf")
    connect_count: int = 0

    def mark_success(self) -> None:
        self.health = TransportHealth.HEALTHY
        self.failure_count = 0
        self.retry_delay = _BASE_RETRY_DELAY

    def mark_failure(self) -> None:
        self.failure_count += 1
        self.last_failure = time.monotonic()
        self.retry_delay = min(self.retry_delay * 2, _MAX_RETRY_DELAY)
        if self.failure_count >= 3:
            self.health = TransportHealth.FAILED
        else:
            self.health = TransportHealth.DEGRADED

    def is_available(self) -> bool:
        if self.health == TransportHealth.HEALTHY:
            return True
        if self.health == TransportHealth.UNKNOWN:
            return True
        # Exponential backoff: try again after retry_delay
        return (time.monotonic() - self.last_failure) >= self.retry_delay


class TransportManager:
    """Manages a pool of transports and applies a selection strategy.

    Usage::

        mgr = TransportManager(strategy=TransportStrategy.FAILOVER)
        mgr.add(tcp_transport, priority=0)
        mgr.add(dns_transport, priority=10)

        transport = await mgr.select()   # picks best available
    """

    def __init__(self, strategy: TransportStrategy = TransportStrategy.FAILOVER) -> None:
        self._strategy = strategy
        self._entries: list[TransportEntry] = []
        self._rr_index: int = 0
        self._lock = anyio.Lock()
        # anyio.Lock ensures compatibility across async backends.

    def add(self, transport: Transport, priority: int = 0) -> None:
        """Register a transport with the given priority (lower = higher)."""
        entry = TransportEntry(transport=transport, priority=priority)
        self._entries.append(entry)
        self._entries.sort(key=lambda e: e.priority)
        log.info(
            "transport_manager.added",
            transport=str(transport.transport_id),
            priority=priority,
            strategy=self._strategy.value,
        )

    def remove(self, transport_id: TransportId) -> None:
        """Remove transport(s) matching *transport_id*."""
        self._entries = [e for e in self._entries if e.transport.transport_id != transport_id]

    async def select(self) -> Transport:
        """Return the best transport according to the current strategy.

        Raises:
            TransportError: If no transport is available.
        """
        async with self._lock:
            available = [e for e in self._entries if e.is_available()]
            if not available:
                raise TransportError("No transports available — all failed or not configured.")

            if self._strategy == TransportStrategy.FAILOVER:
                entry = available[0]
            elif self._strategy == TransportStrategy.ROUND_ROBIN:
                self._rr_index = self._rr_index % len(available)
                entry = available[self._rr_index]
                self._rr_index += 1
            else:  # lowest-latency
                entry = min(available, key=lambda e: e.rtt_ms)

            entry.connect_count += 1
            return entry.transport

    def mark_success(self, transport_id: TransportId) -> None:
        """Record a successful operation on *transport_id*."""
        for e in self._entries:
            if e.transport.transport_id == transport_id:
                e.mark_success()
                break

    def mark_failure(self, transport_id: TransportId) -> None:
        """Record a failure on *transport_id* (triggers backoff)."""
        for e in self._entries:
            if e.transport.transport_id == transport_id:
                e.mark_failure()
                log.warning(
                    "transport_manager.transport_failed",
                    transport=str(transport_id),
                    failure_count=e.failure_count,
                    next_retry_in=e.retry_delay,
                )
                break

    def status(self) -> list[dict[str, Any]]:
        """Return a summary of all transports and their health status."""
        return [
            {
                "transport_id": str(e.transport.transport_id),
                "priority": e.priority,
                "health": e.health.value,
                "failure_count": e.failure_count,
                "rtt_ms": e.rtt_ms if e.rtt_ms != float("inf") else None,
                "connect_count": e.connect_count,
                "available": e.is_available(),
            }
            for e in self._entries
        ]

    @property
    def strategy(self) -> TransportStrategy:
        return self._strategy

    @strategy.setter
    def strategy(self, value: TransportStrategy) -> None:
        self._strategy = value
