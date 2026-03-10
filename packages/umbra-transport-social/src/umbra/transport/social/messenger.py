"""Messenger transport stub.

Routes tunnel data through Facebook Messenger direct messages.

Status: Stub implementation — authentication and message delivery are
        functional, but deep integration requires a Messenger bridge
        similar to the WhatsApp Baileys bridge. See ARCHITECTURE.md §11.
"""

from __future__ import annotations

import asyncio
import contextlib

import aiohttp

from umbra.common.config import MessengerConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("messenger")


class MessengerTransport(BaseTransport):
    """Facebook Messenger transport (bridge-mode implementation).

    This transport operates in "bridge mode"—it communicates with an
    external local bridge process (recommended) that is responsible for
    interacting with Facebook Messenger (cookie extraction, 2FA,
    long-lived sessions). A bridge decouples fragile scraping/auth logic
    from the core Python code and mirrors the existing WhatsApp Baileys
    bridge architecture described in docs/ARCHITECTURE.md §11.

    Usage:
      - Run a Messenger bridge (HTTP API) locally and set bridge_url to
        the bridge address (default: http://localhost:17000).
      - The bridge exposes /send and /recv endpoints which accept raw
        bytes for the transport name ("messenger").

    Implementation details:
      - Uses aiohttp for HTTP bridge communication (asyncio-based).
      - Maintains an asyncio.Queue as a receive buffer filled by a
        background long-polling task.

    This implementation is intentionally minimal and well-documented to
    allow replacement with a direct aiohttp Messenger client in future.
    """

    config_model = MessengerConfig

    def __init__(
        self,
        bridge_url: str = "http://127.0.0.1:17000",
        encoding: str = "base65536",
        rate_limit: str = "15/minute",
    ) -> None:
        # Configuration
        self.bridge_url = bridge_url.rstrip("/")
        self.encoding = encoding
        self.rate_limit = rate_limit

        # Runtime
        self._session: aiohttp.ClientSession | None = None
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._recv_task: asyncio.Task[None] | None = None
        self._connected = False

    async def connect(self, address: str = "", **kwargs: object) -> None:
        """Connect to the bridge. Accepts optional 'timeout' in kwargs for the health check.

        Args:
            address: (Optional) peer identifier; unused in bridge-mode but kept for
                compatibility with BaseTransport.connect signature.
        """
        timeout = 10.0
        if isinstance(kwargs, dict):
            val = kwargs.get("timeout", 10.0)
            if isinstance(val, int | float | str):
                timeout = float(val)
        try:
            self._session = aiohttp.ClientSession()
            # Quick health-check to ensure the bridge is responsive
            async with self._session.get(
                f"{self.bridge_url}/health",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    raise TransportError(f"Bridge health-check failed: {resp.status}")
        except Exception as exc:  # pragma: no cover - surface friendly error
            raise TransportError("Failed to connect to Messenger bridge") from exc

        # Start long-poll receive task
        self._recv_task = asyncio.create_task(self._recv_loop())
        self._connected = True

    async def _recv_loop(self) -> None:
        """Background task: long-poll /recv on the bridge and enqueue bytes."""
        assert self._session is not None
        url = f"{self.bridge_url}/recv?transport=messenger"
        while True:
            try:
                async with self._session.get(url, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        await self._recv_queue.put(data)
                    else:
                        log.debug("Bridge returned non-200 from /recv: %s", resp.status)
            except asyncio.CancelledError:
                break
            except Exception:
                # Backoff to avoid tight loop on bridge failures
                await asyncio.sleep(1)

    async def send(self, data: bytes) -> None:
        """Send bytes to the bridge which will deliver them via Messenger.

        Raises:
            TransportError: On HTTP errors from the bridge.
        """
        if not self._session:
            raise TransportError("Transport is not connected")
        url = f"{self.bridge_url}/send?transport=messenger"
        try:
            async with self._session.post(
                url, data=data, timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status != 200:
                    raise TransportError(f"Bridge send failed: {resp.status}")
        except Exception as exc:  # pragma: no cover - bubble friendly error
            raise TransportError("Failed to send via Messenger bridge") from exc

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Receive the next message from the bridge receive buffer."""
        data = await self._recv_queue.get()
        return data[:max_bytes]

    async def close(self) -> None:
        """Gracefully stop background tasks and close HTTP session."""
        self._connected = False
        if self._recv_task:
            self._recv_task.cancel()
            with contextlib.suppress(Exception):
                await self._recv_task
        if self._session:
            await self._session.close()

    @property
    def transport_id(self) -> TransportId:
        return _TRANSPORT_ID

    @property
    def is_connected(self) -> bool:
        return self._connected
