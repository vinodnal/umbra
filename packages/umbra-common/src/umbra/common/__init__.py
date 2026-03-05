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

__all__ = [
    # config
    "UmbraConfig",
    "load_config_or_default",
    # errors
    "UmbraError",
    "TransportError",
    "TransportNotFoundError",
    "TransportDisconnectedError",
    "TransportTimeoutError",
    "RateLimitError",
    "CryptoError",
    "HandshakeError",
    "DecryptionError",
    "ConfigError",
    "ConfigNotFoundError",
    "ProtocolError",
    "FramingError",
    "MultiplexerError",
    "AuthError",
    "UnknownClientError",
    # logging
    "configure_logging",
    "get_logger",
    # types
    "SessionId",
    "TransportId",
    "StreamId",
    "KeyFingerprint",
    "TransportStatus",
    "TunnelState",
    "TransportStrategy",
    "LogLevel",
    "TransportStats",
    "TunnelStats",
    "StreamInfo",
    "SessionInfo",
    # utils
    "TokenBucket",
    "format_bytes",
    "format_duration",
    "key_fingerprint",
]
