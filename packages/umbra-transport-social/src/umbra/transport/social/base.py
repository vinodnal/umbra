"""Social transport — shared base class.

All social media transports (WhatsApp, Messenger, Instagram) inherit from
``SocialTransport``, which provides:

- Uniform ``connect`` / ``send`` / ``recv`` / ``close`` lifecycle.
- Message encoding via the umbra-core ``Encoder`` registry.
- Token-bucket rate limiting with configurable platform presets.
- Recv queue backed by an ``asyncio.Queue``.
- Abstract ``_platform_send`` and ``_platform_setup`` hooks.
"""

from __future__ import annotations

from abc import abstractmethod
import asyncio
import contextlib
from typing import TYPE_CHECKING, Any

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

if TYPE_CHECKING:
    from umbra.common.types import TransportId

log = get_logger(__name__)

# Default recv queue depth — enough for ~1 s of burst at max rate
_QUEUE_DEPTH = 256


class SocialTransport(BaseTransport):
    """Abstract base class for social-media transports.

    Subclasses must implement:
    - ``_platform_setup(address)``  — authenticate and open platform session.
    - ``_platform_send(payload)``   — deliver *payload* (already encoded) to
                                      the relay account.
    - ``_platform_close()``         — graceful platform logout/disconnect.

    Platform-received messages should be delivered by calling
    ``self._enqueue(raw_bytes)`` from within a background receive loop
    started by ``_platform_setup``.
    """

    def __init__(
        self,
        transport_id: TransportId,
        *,
        session_dir: str = "state/social/",
        encoding: str = "base65536",
        rate_limit: str = "6/minute",
        max_message_size: int = 60_000,
        recv_timeout: float = 300.0,
    ) -> None:
        super().__init__(transport_id)
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._max_message_size = max_message_size
        self._recv_timeout = recv_timeout
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._address = ""

    # ────────────────────────────────────── Transport protocol ────────────────

    async def connect(self, address: str, **kwargs: Any) -> None:  # noqa: ANN401
        """Authenticate with the platform and open a channel to *address*.

        Args:
            address: Platform-specific peer identifier
                     (phone number, thread ID, user ID …).
        """
        self._address = address
        log.info("social.connecting", transport=str(self.transport_id), address=address)
        await self._platform_setup(address, **kwargs)
        self._connected = True
        log.info("social.connected", transport=str(self.transport_id), address=address)

    async def accept(self, **kwargs: Any) -> SocialTransport:  # noqa: ANN401
        raise TransportError(
            f"{self.transport_id} does not support server-side accept(); "
            "use a dedicated relay account and call connect()."
        )

    async def send(self, data: bytes) -> None:
        """Encode *data* and deliver via the platform."""
        if not self._connected:
            raise TransportDisconnectedError(str(self.transport_id))

        if len(data) > self._max_message_size:
            raise TransportError(
                f"Payload {len(data)} bytes exceeds max_message_size {self._max_message_size}"
            )

        # Rate-limit: block until a token is available
        await self._rate_limiter.acquire()

        encoded = self._encoder.encode(data)
        encoded_str = encoded.decode("utf-8") if isinstance(encoded, bytes) else encoded
        await self._platform_send(encoded_str)

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Block until a message arrives from the platform."""
        if not self._connected:
            raise TransportDisconnectedError(str(self.transport_id))
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=self._recv_timeout)
        except TimeoutError:
            raise TransportDisconnectedError(
                f"{self.transport_id}: recv timed out after {self._recv_timeout}s"
            ) from None
        return data[:max_bytes]

    async def close(self) -> None:
        """Close the platform session."""
        if self._connected:
            self._connected = False
            with contextlib.suppress(Exception):
                await self._platform_close()
            log.info("social.closed", transport=str(self.transport_id))

    # ──────────────────────────────────────── Internal helpers ────────────────

    def _enqueue(self, raw: str | bytes) -> None:
        """Called by the platform receive loop to deliver incoming messages.

        Decodes the encoded payload and pushes raw tunnel bytes into the
        receive queue.
        """
        try:
            if isinstance(raw, str):
                decoded = self._encoder.decode(raw.encode("utf-8"))
            else:
                decoded = self._encoder.decode(raw)
            if not self._recv_queue.full():
                self._recv_queue.put_nowait(decoded)
            else:
                log.warning(
                    "social.recv_queue_full",
                    transport=str(self.transport_id),
                )
        except Exception as exc:
            log.debug(
                "social.decode_error",
                transport=str(self.transport_id),
                error=str(exc),
            )

    # ──────────────────────────────────────── Abstract hooks ──────────────────

    @abstractmethod
    async def _platform_setup(self, address: str, **kwargs: Any) -> None:  # noqa: ANN401
        """Platform-specific authentication and channel setup."""

    @abstractmethod
    async def _platform_send(self, encoded: str) -> None:
        """Send an already-encoded string to the relay peer."""

    @abstractmethod
    async def _platform_close(self) -> None:
        """Gracefully close the platform connection."""
