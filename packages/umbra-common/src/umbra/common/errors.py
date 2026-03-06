"""Umbra error hierarchy.

All exceptions inherit from UmbraError. Use specific subclasses so callers
can catch at the right granularity. Every error carries a machine-readable
``code`` for API responses.
"""

from __future__ import annotations


class UmbraError(Exception):
    """Base class for all Umbra exceptions."""

    code: str = "umbra_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code

    def __str__(self) -> str:
        return self.message

    def to_dict(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


# ─── Transport errors ──────────────────────────────────────────────────────────


class TransportError(UmbraError):
    """Raised when a transport operation fails (connect, send, recv, etc.)."""

    code = "transport_error"


class TransportNotFoundError(TransportError):
    """Raised when a requested transport is not registered."""

    code = "transport_not_found"

    def __init__(self, name: str) -> None:
        super().__init__(f"Transport not found: {name!r}")
        self.transport_name = name


class TransportDisconnectedError(TransportError):
    """Raised when send/recv is called on a disconnected transport."""

    code = "transport_disconnected"


class TransportTimeoutError(TransportError):
    """Raised when a transport operation times out."""

    code = "transport_timeout"


class RateLimitError(TransportError):
    """Raised when a social media transport hits its rate limit."""

    code = "rate_limit"

    def __init__(self, transport: str, retry_after: float | None = None) -> None:
        msg = f"Rate limit hit on {transport!r}"
        if retry_after is not None:
            msg += f" — retry after {retry_after:.1f}s"
        super().__init__(msg)
        self.transport = transport
        self.retry_after = retry_after


# ─── Crypto errors ─────────────────────────────────────────────────────────────


class CryptoError(UmbraError):
    """Raised for cryptographic failures (bad key, decrypt failure, etc.)."""

    code = "crypto_error"


class HandshakeError(CryptoError):
    """Raised when the Noise IK handshake fails."""

    code = "handshake_failed"


class DecryptionError(CryptoError):
    """Raised when AEAD decryption fails (wrong key, tampered data)."""

    code = "decryption_failed"


# ─── Config errors ─────────────────────────────────────────────────────────────


class ConfigError(UmbraError):
    """Raised for configuration problems."""

    code = "config_error"


class ConfigNotFoundError(ConfigError):
    """Raised when the config file cannot be found."""

    code = "config_not_found"

    def __init__(self, path: str) -> None:
        super().__init__(f"Config file not found: {path}")
        self.path = path


# ─── Protocol errors ───────────────────────────────────────────────────────────


class ProtocolError(UmbraError):
    """Raised for protocol-level violations (unexpected frames, bad state, etc.)."""

    code = "protocol_error"


class FramingError(ProtocolError):
    """Raised when a frame cannot be parsed (bad length, bad encoding, etc.)."""

    code = "framing_error"


class MultiplexerError(ProtocolError):
    """Raised for yamux-level errors (bad stream state, GO_AWAY received, etc.)."""

    code = "mux_error"


# ─── Auth errors ───────────────────────────────────────────────────────────────


class AuthError(UmbraError):
    """Raised when authentication or authorization fails."""

    code = "auth_error"


class UnknownClientError(AuthError):
    """Raised when the client's public key is not in the allowed list."""

    code = "unknown_client"

    def __init__(self, fingerprint: str) -> None:
        super().__init__(f"Unknown client key: {fingerprint}")
        self.fingerprint = fingerprint
