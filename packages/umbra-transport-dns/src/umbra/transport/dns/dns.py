"""DNS tunneling transport.

Tunnels data through DNS TXT queries and responses.
This is the last-resort transport when all other methods are blocked.

Data flow (client → server):
  1. Client encodes payload as base32 DNS label
  2. Sends TXT query: <encoded>.<session_id>.tunnel.example.com
  3. Server decodes the query, queues response data in TXT answers
  4. Client polls for answers periodically (200ms default)

Encoding:
  - base32 (RFC 4648) — DNS-safe alphabet
  - Payload split into 63-byte DNS label chunks
  - Each message wrapped in a sequence number prefix

Limitations:
  - ~200-400 bytes/s throughput (DNS query rate limited)
  - High latency (~200ms poll interval)
  - Best for: low-bandwidth control channels or final fallback
"""

from __future__ import annotations

from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("dns")


class DnsTransport(BaseTransport):
    """DNS tunneling transport (stub).

    TODO: Implement using dnspython for query sending/receiving.
    See docs/ARCHITECTURE.md §13.
    """

    def __init__(
        self,
        domain: str = "",
        resolver: str = "8.8.8.8",
        poll_interval: int = 200,   # ms
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._domain = domain
        self._resolver = resolver
        self._poll_ms = poll_interval
        self._session_token = ""

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect via DNS tunneling.

        Args:
            address: DNS server address "host:53" (the Umbra DNS server).
        """
        raise TransportError(
            "DnsTransport is not yet implemented. "
            "See docs/ARCHITECTURE.md §13 for the tunnel protocol design."
        )

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        raise TransportError("DnsTransport.send() not implemented")

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        raise TransportError("DnsTransport.recv() not implemented")
