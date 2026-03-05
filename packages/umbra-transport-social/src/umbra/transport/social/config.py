"""WhatsApp transport config.

Standalone config class for the WhatsApp transport, extending the common
``BaseTransportConfig`` with WhatsApp-specific validation.
"""

from __future__ import annotations

import re

from pydantic import field_validator

from umbra.common.config import BaseTransportConfig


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

    bridge_script: str = (
        "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js"
    )
    """Path to the compiled Baileys bridge entry point."""

    bridge_timeout: float = 30.0
    """Seconds to wait for the bridge to become ready (QR scanned) on first start."""

    @field_validator("encoding")
    @classmethod
    def validate_encoding(cls, v: str) -> str:
        allowed = {"base65536", "base2048", "base64", "file_attachment"}
        if v not in allowed:
            raise ValueError(f"encoding must be one of {allowed!r}, got {v!r}")
        return v

    @field_validator("rate_limit")
    @classmethod
    def validate_rate_limit(cls, v: str) -> str:
        pattern = re.compile(r"^\d+/(second|minute|hour)$")
        if not pattern.match(v):
            raise ValueError(
                f"rate_limit must be '<int>/second|minute|hour', got {v!r}"
            )
        return v


__all__ = ["WhatsAppConfig"]
