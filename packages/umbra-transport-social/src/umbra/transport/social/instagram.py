"""Instagram transport stub.

Routes tunnel data through Instagram Direct Messages.

Status: Stub — same architecture as MessengerTransport.
Rate limits: 3/minute (very conservative — Instagram DM limits are tight).
"""

from __future__ import annotations

from umbra.common.config import InstagramConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("instagram")


class InstagramTransport(BaseTransport):
    """Instagram DM transport (stub).

    TODO: Implement using Instagram Graph API + unofficial login.
    See docs/ARCHITECTURE.md §12.
    """

    config_model = InstagramConfig

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/instagram/",
        encoding: str = "base65536",
        rate_limit: str = "3/minute",
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._username = username
        self._password = password
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)

    async def connect(self, address: str, **kwargs: object) -> None:
        raise TransportError(
            "InstagramTransport is not yet implemented. See docs/ARCHITECTURE.md §12."
        )

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        raise TransportError("InstagramTransport.send() not implemented")

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        raise TransportError("InstagramTransport.recv() not implemented")
