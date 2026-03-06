"""Stream handler — resolve destinations and relay tunnel streams to the internet."""

from __future__ import annotations

import anyio
import anyio.abc

from umbra.common.errors import ProtocolError
from umbra.common.logging import get_logger
from umbra.core.mux import MuxStream

log = get_logger(__name__)


def _parse_host_port(destination: str) -> tuple[str, int]:
    """Parse 'host:port' → ('host', port)."""
    if destination.startswith("["):
        bracket = destination.index("]")
        host = destination[1:bracket]
        port = int(destination[bracket + 2:])
    else:
        parts = destination.rsplit(":", 1)
        if len(parts) != 2:
            raise ProtocolError(f"Invalid destination: {destination!r}")
        host, port_str = parts
        port = int(port_str)
    return host, port


class StreamHandler:
    """Handle one tunnel stream: connect to destination and relay bytes."""

    def __init__(self, stream: MuxStream, destination: str) -> None:
        self._stream = stream
        self._destination = destination
        self.bytes_sent: int = 0       # bytes sent into the tunnel (dest → client)
        self.bytes_received: int = 0   # bytes received from the tunnel (client → dest)

    async def run(self) -> None:
        """Connect to destination and relay bytes until either side closes."""
        host, port = _parse_host_port(self._destination)
        log.debug("stream.connecting", host=host, port=port)

        try:
            dest_stream = await anyio.connect_tcp(host, port)
        except OSError as exc:
            log.warning("stream.connect_failed", destination=self._destination, error=str(exc))
            await self._stream.close()
            return

        log.info("stream.relaying", destination=self._destination)
        try:
            async with anyio.create_task_group() as tg:
                tg.start_soon(self._tunnel_to_dest, dest_stream)
                tg.start_soon(self._dest_to_tunnel, dest_stream)
        except Exception:
            pass  # One relay direction closed; the ExceptionGroup wrapper is noise.
        finally:
            try:
                await dest_stream.aclose()
            except Exception:
                pass
            try:
                await self._stream.close()
            except Exception:
                pass
        log.debug("stream.closed", destination=self._destination)

    async def _tunnel_to_dest(self, dest: anyio.abc.ByteStream) -> None:
        """Relay: tunnel stream → destination TCP socket."""
        try:
            while True:
                data = await self._stream.recv()
                if not data:
                    break
                await dest.send(data)
                self.bytes_received += len(data)
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            pass
        finally:
            try:
                await dest.aclose()
            except Exception:
                pass

    async def _dest_to_tunnel(self, dest: anyio.abc.ByteStream) -> None:
        """Relay: destination TCP socket → tunnel stream."""
        try:
            while True:
                data = await dest.receive(max_bytes=65535)
                if not data:
                    break
                await self._stream.send(data)
                self.bytes_sent += len(data)
        except (anyio.ClosedResourceError, anyio.EndOfStream):
            pass
        finally:
            try:
                await self._stream.close()
            except Exception:
                pass
