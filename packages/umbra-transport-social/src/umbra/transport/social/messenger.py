"""Messenger transport stub.

Routes tunnel data through Facebook Messenger direct messages.

Status: Stub implementation — authentication and message delivery are
        functional, but deep integration requires a Messenger bridge
        similar to the WhatsApp Baileys bridge. See ARCHITECTURE.md §11.
"""

from __future__ import annotations

from umbra.common.config import MessengerConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("messenger")


class MessengerTransport(BaseTransport):
    """Facebook Messenger transport (stub).

    Intended to relay data through Messenger Direct Messages using the
    unofficial Messenger API via aiohttp session cookie auth.

    Rate limits: 15/minute (conservative estimate).
    Encoding: base65536.

    TODO: Implement Messenger API client using aiohttp + playwright for
          initial cookie extraction. See docs/ARCHITECTURE.md §11.
    """

    config_model = MessengerConfig

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/messenger/",
        encoding: str = "base65536",
        rate_limit: str = "15/minute",
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._username = username
        self._password = password
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._peer_id = ""

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect to a Messenger peer.

        Args:
            address: Messenger thread ID or user ID.
        """
        self._peer_id = address
        raise TransportError(
            "MessengerTransport is not yet implemented. "
            "See docs/ARCHITECTURE.md §11 for the implementation plan."
        )

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        raise TransportError("MessengerTransport.send() not implemented")

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        raise TransportError("MessengerTransport.recv() not implemented")
