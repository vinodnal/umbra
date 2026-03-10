"""Stream handler — resolve destinations and relay tunnel streams to the internet.

Each ``StreamHandler`` manages one logical mux stream from a client:

1. Parse the target ``host:port`` from the destination string.
2. Open a direct TCP connection to the destination with a configurable timeout.
3. Relay bytes bidirectionally until either end closes or an error occurs.
4. Update cumulative byte counters so the parent session's stats stay accurate.

Relay is fully bidirectional: ``_tunnel_to_dest`` and ``_dest_to_tunnel`` run
as sibling tasks in a task group.  When either direction hits an EOF or error
the entire task group is cancelled and both sides are closed cleanly.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import anyio
import anyio.abc

from umbra.common.errors import ProtocolError, TransportError
from umbra.common.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from umbra.core.mux import MuxStream

log = get_logger(__name__)


def _parse_host_port(destination: str) -> tuple[str, int]:
    """Parse 'host:port' → ('host', port)."""
    if destination.startswith("["):
        bracket = destination.index("]")
        host = destination[1:bracket]
        port = int(destination[bracket + 2 :])
    else:
        parts = destination.rsplit(":", 1)
        if len(parts) != 2:
            raise ProtocolError(f"Invalid destination: {destination!r}")
        host, port_str = parts
        port = int(port_str)
    return host, port


# Default per-stream timeouts
_CONNECT_TIMEOUT: float = 15.0  # seconds to establish destination TCP connection
_RELAY_CHUNK: int = 65535  # bytes per receive call


class StreamHandler:
    """Handle one tunnel stream: connect to destination and relay bytes.

    Args:
        stream:          The inbound mux stream from the client.
        destination:     Target address as ``"host:port"``.
        connect_timeout: Seconds to wait for the destination TCP connection.
                         Defaults to :data:`_CONNECT_TIMEOUT`.
        on_activity:     Optional callback invoked whenever bytes are relayed.
                         Used by the server daemon to update session activity
                         timestamps (``Session.touch()``).

    Counters:
        bytes_sent:     Bytes forwarded *into* the tunnel (dest → client).
        bytes_received: Bytes forwarded *from* the tunnel (client → dest).
    """

    def __init__(
        self,
        stream: MuxStream,
        destination: str,
        *,
        connect_timeout: float = _CONNECT_TIMEOUT,
        on_activity: Callable[[], None] | None = None,
    ) -> None:
        self._stream = stream
        self._destination = destination
        self._connect_timeout = connect_timeout
        self._on_activity = on_activity
        self.bytes_sent: int = 0
        self.bytes_received: int = 0

    async def run(self) -> None:
        """Connect to destination and relay bytes until either side closes.

        The method is fully self-contained: it opens the destination TCP
        connection, relays both directions concurrently, and ensures both
        the mux stream and destination socket are closed on exit regardless
        of how the relay ends (normal EOF, error, or external cancellation).
        """
        host, port = _parse_host_port(self._destination)
        log.debug("stream.connecting", host=host, port=port, timeout=self._connect_timeout)

        try:
            with anyio.fail_after(self._connect_timeout):
                dest_stream = await anyio.connect_tcp(host, port)
        except TimeoutError:
            log.warning(
                "stream.connect_timeout",
                destination=self._destination,
                timeout=self._connect_timeout,
            )
            await _close_silent(self._stream)
            return
        except OSError as exc:
            log.warning("stream.connect_failed", destination=self._destination, error=str(exc))
            await _close_silent(self._stream)
            return

        log.info("stream.relaying", destination=self._destination)
        try:
            async with anyio.create_task_group() as tg:
                tg.start_soon(self._tunnel_to_dest, dest_stream, tg.cancel_scope)
                tg.start_soon(self._dest_to_tunnel, dest_stream, tg.cancel_scope)
        except* (anyio.ClosedResourceError, anyio.EndOfStream, OSError, TransportError):
            # Normal relay termination conditions — not errors worth logging.
            pass
        except* Exception as exc_group:
            for e in exc_group.exceptions:
                log.debug(
                    "stream.relay_error",
                    destination=self._destination,
                    error=str(e),
                    exc_type=type(e).__name__,
                )
        finally:
            await _close_silent(dest_stream)
            await _close_silent(self._stream)
        log.debug("stream.closed", destination=self._destination)

    async def _tunnel_to_dest(
        self, dest: anyio.abc.ByteStream, cancel_scope: anyio.CancelScope
    ) -> None:
        """Relay bytes from the tunnel stream to the destination socket.

        Cancels the shared scope when the tunnel side closes so that
        ``_dest_to_tunnel`` shuts down promptly.
        """
        try:
            while True:
                data = await self._stream.recv()
                if not data:
                    break
                await dest.send(data)
                self.bytes_received += len(data)
                log.trace(
                    "stream.relay.tunnel_to_dest",
                    destination=self._destination,
                    chunk_len=len(data),
                    total_received=self.bytes_received,
                )
                if self._on_activity:
                    self._on_activity()
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            pass
        finally:
            cancel_scope.cancel()

    async def _dest_to_tunnel(
        self, dest: anyio.abc.ByteStream, cancel_scope: anyio.CancelScope
    ) -> None:
        """Relay bytes from the destination socket back to the tunnel stream.

        Cancels the shared scope when the destination side closes so that
        ``_tunnel_to_dest`` shuts down promptly.
        """
        try:
            while True:
                data = await dest.receive(max_bytes=_RELAY_CHUNK)
                if not data:
                    break
                await self._stream.send(data)
                self.bytes_sent += len(data)
                log.trace(
                    "stream.relay.dest_to_tunnel",
                    destination=self._destination,
                    chunk_len=len(data),
                    total_sent=self.bytes_sent,
                )
                if self._on_activity:
                    self._on_activity()
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            pass
        finally:
            cancel_scope.cancel()


async def _close_silent(obj: object) -> None:
    """Close *obj* without raising — tolerates objects without a close method."""
    close = getattr(obj, "aclose", None) or getattr(obj, "close", None)
    if close is None:
        return
    with contextlib.suppress(Exception):
        result = close()
        if hasattr(result, "__await__"):
            await result
