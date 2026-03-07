"""Social transport configs.

Re-exports the canonical ``WhatsAppConfig`` and ``TwitterConfig`` from
``umbra.common.config``.  All fields, defaults, and validators are defined
there alongside ``UmbraConfig`` so there is a single source of truth.

Import from here *or* directly from ``umbra.common.config`` — they are the
same objects.
"""

from umbra.common.config import (
    BaseTransportConfig,
    InstagramConfig,
    MessengerConfig,
    TwitterConfig,
    WhatsAppConfig,
)

__all__ = [
    "BaseTransportConfig",
    "InstagramConfig",
    "MessengerConfig",
    "TwitterConfig",
    "WhatsAppConfig",
]
