"""Social transport configs.

Standalone config classes for social media transports, extending the common
``BaseTransportConfig`` with platform-specific validation.
"""

from __future__ import annotations

import re

from pydantic import field_validator

from umbra.common.config import BaseTransportConfig

# ── Shared validator helper ────────────────────────────────────────────────────

_ALLOWED_ENCODINGS: frozenset[str] = frozenset(
    {"base65536", "base2048", "base64", "file_attachment"}
)
_RATE_LIMIT_RE = re.compile(r"^\d+/(second|minute|hour)$")


class WhatsAppConfig(BaseTransportConfig):
    """Configuration for the WhatsApp Baileys bridge transport."""

    phone: str = ""
    """Phone number of the relay WhatsApp account (E.164 format).
    Example: ``"+12025551234"``
    """

    session_dir: str = "state/whatsapp/"
    """Directory where Baileys session credentials are persisted."""

    encoding: str = "base65536"
    """Encoding scheme for messages.
    One of ``"base65536"``, ``"base2048"``, ``"base64"``, ``"file_attachment"``.
    """

    rate_limit: str = "6/minute"
    """Token bucket rate limit string.  Format: ``"<tokens>/<unit>"``
    where unit is ``second``, ``minute``, or ``hour``.
    """

    max_message_size: int = 60_000
    """Maximum encoded payload size per WhatsApp message (bytes)."""

    bridge_node_path: str = "node"
    """Path to the ``node`` executable."""

    bridge_script: str = "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js"
    """Path to the compiled Baileys bridge entry point."""

    bridge_timeout: float = 30.0
    """Seconds to wait for the bridge to become ready (QR scanned) on first start."""

    @field_validator("encoding")
    @classmethod
    def validate_encoding(cls, v: str) -> str:
        if v not in _ALLOWED_ENCODINGS:
            raise ValueError(f"encoding must be one of {_ALLOWED_ENCODINGS!r}, got {v!r}")
        return v

    @field_validator("rate_limit")
    @classmethod
    def validate_rate_limit(cls, v: str) -> str:
        if not _RATE_LIMIT_RE.match(v):
            raise ValueError(f"rate_limit must be '<int>/second|minute|hour', got {v!r}")
        return v


__all__ = ["InstagramConfig", "MessengerConfig", "TwitterConfig", "WhatsAppConfig"]


# ── Messenger config ───────────────────────────────────────────────────────────


class MessengerConfig(BaseTransportConfig):
    """Configuration for the Facebook Messenger transport (aiohttp/mbasic)."""

    username: str = ""
    """Facebook email or username used to authenticate."""

    password: str = ""
    """Account password. Prefer setting via ``UMBRA_TRANSPORT_MESSENGER_PASSWORD``."""

    address: str = ""
    """Numeric Facebook user ID or Messenger thread ID of the peer/relay account.
    Example: ``"100005475062230"``
    """

    session_dir: str = "state/messenger/"
    """Directory where session cookies are persisted as ``cookies.json``."""

    encoding: str = "base65536"
    """Encoding scheme for DM payloads.
    One of ``"base65536"``, ``"base2048"``, ``"base64"``, ``"file_attachment"``.
    """

    rate_limit: str = "15/minute"
    """Token-bucket rate limit for outgoing DMs.
    Format: ``"<tokens>/<unit>"`` where unit is ``second``, ``minute``, or ``hour``.
    """

    max_message_size: int = 9_000
    """Maximum encoded payload size per Messenger message (characters)."""

    poll_interval: float = 3.0
    """Seconds between consecutive thread-page polls on the receive path."""

    recv_timeout: float = 300.0
    """Seconds ``recv()`` waits for data before raising ``TransportDisconnectedError``."""

    @field_validator("encoding")
    @classmethod
    def validate_encoding(cls, v: str) -> str:
        if v not in _ALLOWED_ENCODINGS:
            raise ValueError(f"encoding must be one of {_ALLOWED_ENCODINGS!r}, got {v!r}")
        return v

    @field_validator("rate_limit")
    @classmethod
    def validate_rate_limit(cls, v: str) -> str:
        if not _RATE_LIMIT_RE.match(v):
            raise ValueError(f"rate_limit must be '<int>/second|minute|hour', got {v!r}")
        return v


# ── Instagram config ───────────────────────────────────────────────────────────


class InstagramConfig(BaseTransportConfig):
    """Configuration for the Instagram DM transport (instagrapi thread-pool)."""

    username: str = ""
    """Instagram username used to authenticate."""

    password: str = ""
    """Account password. Prefer setting via ``UMBRA_TRANSPORT_INSTAGRAM_PASSWORD``."""

    address: str = ""
    """Numeric Instagram user ID of the peer/relay account.
    Example: ``"123456789"``
    Obtain via instagrapi: ``cl.user_id_from_username("relay_account")``.
    """

    session_dir: str = "state/instagram/"
    """Directory where instagrapi session JSON is persisted."""

    encoding: str = "base65536"
    """Encoding scheme for DM payloads.
    One of ``"base65536"``, ``"base2048"``, ``"base64"``, ``"file_attachment"``.
    """

    rate_limit: str = "3/minute"
    """Token-bucket rate limit — Instagram DM limits are tight.
    Format: ``"<tokens>/<unit>"`` where unit is ``second``, ``minute``, or ``hour``.
    """

    max_message_size: int = 20_000
    """Maximum encoded payload size per Instagram DM (characters)."""

    poll_interval: float = 10.0
    """Seconds between consecutive DM-thread polls on the receive path."""

    recv_timeout: float = 300.0
    """Seconds ``recv()`` waits for data before raising ``TransportDisconnectedError``."""

    @field_validator("encoding")
    @classmethod
    def validate_encoding(cls, v: str) -> str:
        if v not in _ALLOWED_ENCODINGS:
            raise ValueError(f"encoding must be one of {_ALLOWED_ENCODINGS!r}, got {v!r}")
        return v

    @field_validator("rate_limit")
    @classmethod
    def validate_rate_limit(cls, v: str) -> str:
        if not _RATE_LIMIT_RE.match(v):
            raise ValueError(f"rate_limit must be '<int>/second|minute|hour', got {v!r}")
        return v


# ── Twitter/X config ───────────────────────────────────────────────────────────


class TwitterConfig(BaseTransportConfig):
    """Configuration for the Twitter/X DM transport (twikit-based)."""

    username: str = ""
    """Twitter/X username (without @) used to authenticate."""

    email: str = ""
    """Email address associated with the Twitter/X account."""

    password: str = ""
    """Account password. Prefer setting via ``UMBRA_TRANSPORT_TWITTER_PASSWORD``."""

    address: str = ""
    """Numeric Twitter/X user ID of the peer/relay account to exchange DMs with.
    Example: ``"123456789"``
    Obtain via the Twitter web client or:
    ``python -c "import asyncio; import twikit; ...""
    """

    session_dir: str = "state/twitter/"
    """Directory where twikit session cookies are persisted as ``cookies.json``."""

    encoding: str = "base65536"
    """Encoding scheme for DM payloads.
    One of ``"base65536"``, ``"base2048"``, ``"base64"``, ``"file_attachment"``.
    """

    rate_limit: str = "12/minute"
    """Token-bucket rate limit for outgoing DMs.
    Twitter's internal API allows ~187 sends per 15-minute window (≈ 12.5/min).
    Format: ``"<tokens>/<unit>"`` where unit is ``second``, ``minute``, or ``hour``.
    """

    poll_interval: float = 2.0
    """Seconds between consecutive DM history polls on the receive path.
    At 2 s, the poller uses ~60/900 of the allowed ``get_dm_history`` budget
    per 15-minute window — leaving 93 % headroom.
    """

    max_message_size: int = 2400
    """Maximum binary payload per DM (bytes).
    base65536 at 10 000 chars/DM encodes ~2 440 bytes; 2 400 leaves a safety margin.
    """

    recv_timeout: float = 300.0
    """Seconds ``recv()`` waits for data before raising ``TransportDisconnectedError``."""

    @field_validator("encoding")
    @classmethod
    def validate_encoding(cls, v: str) -> str:
        if v not in _ALLOWED_ENCODINGS:
            raise ValueError(f"encoding must be one of {_ALLOWED_ENCODINGS!r}, got {v!r}")
        return v

    @field_validator("rate_limit")
    @classmethod
    def validate_rate_limit(cls, v: str) -> str:
        if not _RATE_LIMIT_RE.match(v):
            raise ValueError(f"rate_limit must be '<int>/second|minute|hour', got {v!r}")
        return v
