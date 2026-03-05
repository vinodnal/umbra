"""Umbra shared types — newtypes, enums, and data classes used across all packages."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import NewType

# ─── Typed newtypes ────────────────────────────────────────────────────────────

SessionId = NewType("SessionId", str)
TransportId = NewType("TransportId", str)
StreamId = NewType("StreamId", int)
KeyFingerprint = NewType("KeyFingerprint", str)


# ─── Enums ─────────────────────────────────────────────────────────────────────

class TransportStatus(str, Enum):
    """Lifecycle state of a transport connection."""

    IDLE = "idle"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DEGRADED = "degraded"       # Connected but experiencing issues
    DISCONNECTED = "disconnected"
    BANNED = "banned"           # Social media account banned


class TunnelState(str, Enum):
    """Overall state of the tunnel."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    RECONNECTING = "reconnecting"
    FAILED = "failed"


class TransportStrategy(str, Enum):
    """Strategy for selecting among multiple configured transports."""

    FAILOVER = "failover"           # Use primary; fall back on failure
    ROUND_ROBIN = "round-robin"     # Distribute connections across transports
    LOWEST_LATENCY = "lowest-latency"  # Always use the fastest transport


class LogLevel(str, Enum):
    TRACE = "trace"
    DEBUG = "debug"
    INFO = "info"
    WARN = "warn"
    ERROR = "error"


# ─── Stats dataclasses ─────────────────────────────────────────────────────────

@dataclass
class TransportStats:
    """Runtime statistics for a single transport instance."""

    transport_id: TransportId
    status: TransportStatus = TransportStatus.IDLE
    bytes_sent: int = 0
    bytes_received: int = 0
    messages_sent: int = 0
    messages_received: int = 0
    errors: int = 0
    latency_ms: float | None = None         # Last measured round-trip latency
    connected_at: float | None = None       # Unix timestamp
    last_activity: float = field(default_factory=time.monotonic)

    @property
    def uptime_seconds(self) -> float | None:
        if self.connected_at is None:
            return None
        return time.time() - self.connected_at


@dataclass
class TunnelStats:
    """Aggregated statistics across all transports for the tunnel session."""

    state: TunnelState = TunnelState.STOPPED
    bytes_sent: int = 0
    bytes_received: int = 0
    active_streams: int = 0
    total_streams: int = 0
    active_sessions: int = 0
    started_at: float | None = None
    transport_stats: dict[TransportId, TransportStats] = field(default_factory=dict)

    @property
    def uptime_seconds(self) -> float | None:
        if self.started_at is None:
            return None
        return time.time() - self.started_at


@dataclass
class StreamInfo:
    """Metadata for an active mux stream."""

    stream_id: StreamId
    session_id: SessionId
    transport_id: TransportId
    destination: str        # "host:port"
    bytes_sent: int = 0
    bytes_received: int = 0
    opened_at: float = field(default_factory=time.monotonic)


@dataclass
class SessionInfo:
    """Metadata for an authenticated client session."""

    session_id: SessionId
    client_key: KeyFingerprint
    transport_id: TransportId
    remote_addr: str
    active_streams: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    connected_at: float = field(default_factory=time.time)
