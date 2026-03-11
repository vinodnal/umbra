"""Instagram transport stub.

Routes tunnel data through Instagram Direct Messages.

Status: Stub — same architecture as MessengerTransport.
Rate limits: 3/minute (very conservative — Instagram DM limits are tight).
"""

from __future__ import annotations

import asyncio
import contextlib

import aiohttp

from umbra.common.config import InstagramConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("instagram")


class InstagramTransport(BaseTransport):
    """Instagram DM transport (bridge-mode implementation).

    Similar to MessengerTransport this implementation targets an external
    bridge process which interacts with Instagram (Graph API or
    unofficial endpoints). The bridge approach keeps fragile auth and
    scraping logic out of the core repository.

    Usage:
      - Run an Instagram bridge exposing /send and /recv endpoints.
      - Configure bridge_url to point to the running bridge.

    Notes:
      - Rate limits are conservative and must be tuned to the real
        bridge behaviour.
    """

    config_model = InstagramConfig

    def __init__(
        self,
        bridge_url: str = "http://127.0.0.1:17001",
        encoding: str = "base65536",
        rate_limit: str = "3/minute",
    ) -> None:
        self.bridge_url = bridge_url.rstrip("/")
        self.encoding = encoding
        self.rate_limit = rate_limit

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
        """Connect to the bridge and start receive loop."""
        try:
            self._session = aiohttp.ClientSession()
            async with self._session.get(
                f"{self.bridge_url}/health",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    raise TransportError(f"Bridge health-check failed: {resp.status}")
        except Exception as exc:  # pragma: no cover - friendly error
            raise TransportError("Failed to connect to Instagram bridge") from exc

        self._recv_task = asyncio.create_task(self._recv_loop())
        self._connected = True

    async def _recv_loop(self) -> None:
        url = f"{self.bridge_url}/recv?transport=instagram"
        assert self._session is not None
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
                await asyncio.sleep(1)

    async def send(self, data: bytes) -> None:
        if not self._session:
            raise TransportError("Transport is not connected")
        url = f"{self.bridge_url}/send?transport=instagram"
        try:
            async with self._session.post(
                url, data=data, timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status != 200:
                    raise TransportError(f"Bridge send failed: {resp.status}")
        except Exception as exc:  # pragma: no cover
            raise TransportError("Failed to send via Instagram bridge") from exc

    async def recv(self, max_bytes: int = 65535) -> bytes:
        data = await self._recv_queue.get()
        return data[:max_bytes]

    async def close(self) -> None:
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
