"""Umbra common package — shared types, config, logging, errors."""

from umbra.common.config import UmbraConfig, load_config_or_default
from umbra.common.errors import (
    AuthError,
    ConfigError,
    ConfigNotFoundError,
    CryptoError,
    DecryptionError,
    FramingError,
    HandshakeError,
    MultiplexerError,
    ProtocolError,
    RateLimitError,
    TransportDisconnectedError,
    TransportError,
    TransportNotFoundError,
    TransportTimeoutError,
    UmbraError,
    UnknownClientError,
)
from umbra.common.logging import configure_logging, get_logger
from umbra.common.types import (
    KeyFingerprint,
    LogLevel,
    SessionId,
    SessionInfo,
    StreamId,
    StreamInfo,
    TransportId,
    TransportStats,
    TransportStatus,
    TransportStrategy,
    TunnelState,
    TunnelStats,
)
from umbra.common.utils import TokenBucket, format_bytes, format_duration, key_fingerprint
from umbra.common.version import get_version

__all__ = [
    "AuthError",
    "ConfigError",
    "ConfigNotFoundError",
    "CryptoError",
    "DecryptionError",
    "FramingError",
    "HandshakeError",
    "KeyFingerprint",
    "LogLevel",
    "MultiplexerError",
    "ProtocolError",
    "RateLimitError",
    # types
    "SessionId",
    "SessionInfo",
    "StreamId",
    "StreamInfo",
    # utils
    "TokenBucket",
    "TransportDisconnectedError",
    "TransportError",
    "TransportId",
    "TransportNotFoundError",
    "TransportStats",
    "TransportStatus",
    "TransportStrategy",
    "TransportTimeoutError",
    "TunnelState",
    "TunnelStats",
    # config
    "UmbraConfig",
    # errors
    "UmbraError",
    "UnknownClientError",
    # logging / utils / version
    "configure_logging",
    "format_bytes",
    "format_duration",
    "get_logger",
    "get_version",
    "key_fingerprint",
    "load_config_or_default",
]
