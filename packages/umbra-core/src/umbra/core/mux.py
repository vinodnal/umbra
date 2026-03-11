"""Yamux-style stream multiplexer for Umbra tunnels.

Multiple logical byte streams share a single transport connection.
This is critical for social-media transports which can only maintain
one "conversation" at a time.

Frame format (12 bytes):
    ┌──────────────────────────────────────────────────────────────────┐
    │ Version (1 byte) │ Type (1 byte) │ Flags (2 bytes, big-endian)  │
    │ Stream ID (4 bytes, big-endian)                                  │
    │ Length (4 bytes, big-endian)  — length of following data payload │
    └──────────────────────────────────────────────────────────────────┘

Types:
    0x00 DATA       — stream payload
    0x01 WINDOW_UPD — increase recv window
    0x02 PING       — keepalive
    0x03 GO_AWAY    — session termination

Flags:
    0x0001 SYN  — start a new stream
    0x0002 ACK  — acknowledge SYN
    0x0004 FIN  — half-close (no more data from sender)
    0x0008 RST  — reset / abruptly close stream
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from enum import IntEnum
import struct
from typing import TYPE_CHECKING

import anyio
import anyio.abc

from umbra.common.errors import MultiplexerError, ProtocolError
from umbra.common.logging import get_logger
from umbra.common.types import StreamId

log = get_logger(__name__)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from umbra.core.transport import Transport

# ─── Constants ─────────────────────────────────────────────────────────────────

_MUX_HEADER_LEN = 12
_PROTO_VERSION = 0

_INITIAL_WINDOW = 256 * 1024  # 256 KB receive window per stream
_MAX_STREAM_ID = 0x7FFF_FFFF  # highest valid stream ID


class FrameType(IntEnum):
    DATA = 0x00
    WINDOW_UPDATE = 0x01
    PING = 0x02
    GO_AWAY = 0x03


class FrameFlag(IntEnum):
    SYN = 0x0001
    ACK = 0x0002
    FIN = 0x0004
    RST = 0x0008


# ─── Frame ─────────────────────────────────────────────────────────────────────


@dataclass
class MuxFrame:
    version: int
    frame_type: FrameType
    flags: int
    stream_id: int
    data: bytes = b""

    @property
    def has_flag(self) -> FlagChecker:
        return FlagChecker(self.flags)

    def to_bytes(self) -> bytes:
        header = struct.pack(
            ">BBHI",
            self.version,
            int(self.frame_type),
            self.flags,
            self.stream_id,
        ) + struct.pack(">I", len(self.data))
        return header + self.data

    @classmethod
    def from_header(cls, header: bytes) -> tuple[MuxFrame, int]:
        if len(header) < _MUX_HEADER_LEN:
            raise ProtocolError(f"MuxFrame needs at least {_MUX_HEADER_LEN} bytes")
        version, ftype, flags, stream_id = struct.unpack_from(">BBHI", header)
        data_len = struct.unpack_from(">I", header, 8)[0]
        if version != _PROTO_VERSION:
            raise ProtocolError(f"Unsupported mux protocol version: {version}")
        return cls(
            version=version,
            frame_type=FrameType(ftype),
            flags=flags,
            stream_id=stream_id,
            data=b"",  # caller must read data separately
        ), data_len


class FlagChecker:
    def __init__(self, flags: int) -> None:
        self._flags = flags

    def __call__(self, flag: FrameFlag) -> bool:
        return bool(self._flags & int(flag))


# ─── Stream ────────────────────────────────────────────────────────────────────


class MuxStream:
    """One logical byte stream within a Multiplexer session."""

    def __init__(
        self,
        stream_id: StreamId,
        send_fn: Callable[[MuxFrame], Awaitable[None]],
        recv_window: int = _INITIAL_WINDOW,
    ) -> None:
        self.stream_id = stream_id
        self._send_fn = send_fn
        self._recv_window = recv_window
        self._send_window = recv_window  # remote's advertised window
        self._closed_local = False
        self._closed_remote = False

        # Internal buffer: upstream writes here, recv() reads from here
        self._send_ch: MemoryObjectSendStream[bytes]
        self._recv_ch: MemoryObjectReceiveStream[bytes]
        self._send_ch, self._recv_ch = anyio.create_memory_object_stream(
            max_buffer_size=_INITIAL_WINDOW
        )

    @property
    def is_open(self) -> bool:
        return not (self._closed_local and self._closed_remote)

    async def send(self, data: bytes) -> None:
        """Send data to the remote end of this stream."""
        if self._closed_local:
            raise MultiplexerError(f"Stream {self.stream_id} is half-closed (local)")
        log.trace("mux.stream.send", stream_id=int(self.stream_id), data_len=len(data))
        frame = MuxFrame(
            version=_PROTO_VERSION,
            frame_type=FrameType.DATA,
            flags=0,
            stream_id=int(self.stream_id),
            data=data,
        )
        await self._send_fn(frame)

    async def recv(self) -> bytes:
        """Receive data from the remote end. Empty bytes means EOF."""
        try:
            data = await self._recv_ch.receive()
            log.trace("mux.stream.recv", stream_id=int(self.stream_id), data_len=len(data))
            return data
        except anyio.EndOfStream:
            log.trace("mux.stream.eof", stream_id=int(self.stream_id))
            return b""

    async def close(self) -> None:
        """Half-close: signal FIN to the remote end."""
        if not self._closed_local:
            self._closed_local = True
            frame = MuxFrame(
                version=_PROTO_VERSION,
                frame_type=FrameType.DATA,
                flags=int(FrameFlag.FIN),
                stream_id=int(self.stream_id),
            )
            await self._send_fn(frame)
            await self._send_ch.aclose()

    async def _deliver(self, data: bytes) -> None:
        """Called by Multiplexer to push received data into the buffer."""
        log.trace("mux.stream.deliver", stream_id=int(self.stream_id), data_len=len(data))
        with contextlib.suppress(anyio.ClosedResourceError, anyio.BrokenResourceError):
            # Local side already closed this stream; discard the incoming data.
            # This is a normal race condition: the remote hasn't processed our
            # FIN yet and keeps sending frames — just drop them silently.
            await self._send_ch.send(data)

    def _remote_closed(self) -> None:
        self._closed_remote = True
        self._recv_ch.close()


# ─── Multiplexer ───────────────────────────────────────────────────────────────


class Multiplexer:
    """Yamux stream multiplexer over a single transport connection.

    Usage (client side)::

        mux = Multiplexer(transport, is_client=True)
        async with anyio.create_task_group() as tg:
            tg.start_soon(mux.run)          # drive the mux read loop
            stream = await mux.open_stream()
            await stream.send(b"hello")

    Usage (server side)::

        mux = Multiplexer(transport, is_client=False)
        async with anyio.create_task_group() as tg:
            tg.start_soon(mux.run)
            stream = await mux.accept_stream()
    """

    def __init__(self, transport: object, is_client: bool) -> None:
        self._transport: Transport = transport  # type: ignore[assignment]
        self._is_client = is_client

        # Client uses odd stream IDs, server uses even stream IDs
        self._next_stream_id = 1 if is_client else 2

        self._streams: dict[int, MuxStream] = {}
        self._accept_ch_send: MemoryObjectSendStream[MuxStream]
        self._accept_ch_recv: MemoryObjectReceiveStream[MuxStream]
        self._accept_ch_send, self._accept_ch_recv = anyio.create_memory_object_stream(128)

        self._ping_seq = 0
        self._closed = False
        self._send_lock = anyio.Lock()

    async def open_stream(self) -> MuxStream:
        """Open a new logical stream to the remote peer."""
        sid = StreamId(self._next_stream_id)
        self._next_stream_id += 2  # keep parity (client=odd, server=even)
        stream = MuxStream(sid, self._send_frame)
        self._streams[int(sid)] = stream
        log.debug("mux.stream_open", stream_id=int(sid), role="client")

        # Send SYN
        frame = MuxFrame(
            version=_PROTO_VERSION,
            frame_type=FrameType.DATA,
            flags=int(FrameFlag.SYN),
            stream_id=int(sid),
        )
        await self._send_frame(frame)
        return stream

    async def accept_stream(self) -> MuxStream:
        """Await the next inbound stream opened by the remote peer."""
        return await self._accept_ch_recv.receive()

    async def ping(self) -> None:
        """Send a PING keepalive frame."""
        log.trace("mux.ping_sent", seq=self._ping_seq)
        frame = MuxFrame(
            version=_PROTO_VERSION,
            frame_type=FrameType.PING,
            flags=int(FrameFlag.SYN),
            stream_id=0,
            data=struct.pack(">I", self._ping_seq),
        )
        self._ping_seq += 1
        await self._send_frame(frame)

    async def close(self) -> None:
        """Send a GO_AWAY frame and close all streams."""
        self._closed = True
        log.debug("mux.go_away_sent", active_streams=len(self._streams))
        frame = MuxFrame(
            version=_PROTO_VERSION,
            frame_type=FrameType.GO_AWAY,
            flags=0,
            stream_id=0,
        )
        await self._send_frame(frame)

    async def run(self) -> None:
        """Drive the mux read loop. Run this in a background task.

        Each ``recv()`` call on the underlying (encrypted) transport returns
        exactly one decrypted frame (header + payload). We parse both header
        and data from the single chunk.
        """
        log.debug("mux.run_started", role="client" if self._is_client else "server")
        while not self._closed:
            try:
                raw = await self._transport.recv(max_bytes=65535)
            except (asyncio.CancelledError, OSError) as _exc:
                # Transport-level cancellation or OS errors (socket closed, etc.).
                log.debug("mux.run_transport_error", error=str(_exc))
                break
            except Exception as _exc:
                # Unexpected transport error mapped to a TransportError if available.
                from umbra.common.errors import TransportError

                if isinstance(_exc, TransportError):
                    log.debug("mux.run_transport_error", error=str(_exc))
                else:
                    # Re-raise unexpected exceptions so they are visible during
                    # development/testing rather than being silently swallowed.
                    raise

            log.trace("mux.recv_raw", raw_len=len(raw))
            if len(raw) < _MUX_HEADER_LEN:
                log.debug(
                    "mux.run_short_frame",
                    got=len(raw),
                    need=_MUX_HEADER_LEN,
                )
                break

            frame, data_len = MuxFrame.from_header(raw)

            if data_len > 0:
                frame.data = raw[_MUX_HEADER_LEN : _MUX_HEADER_LEN + data_len]

            await self._handle_frame(frame)

        # Transport disconnected — unblock any tasks waiting on stream.recv()
        # or accept_stream() so they can exit cleanly.
        n_streams = len(self._streams)
        log.debug("mux.run_ended", open_streams_closed=n_streams)
        for stream in list(self._streams.values()):
            stream._remote_closed()
        self._streams.clear()
        with contextlib.suppress(Exception):
            self._accept_ch_send.close()

    async def _handle_frame(self, frame: MuxFrame) -> None:
        if frame.frame_type == FrameType.GO_AWAY:
            log.info("mux.go_away_received")
            self._closed = True
            return

        if frame.frame_type == FrameType.PING:
            if frame.has_flag(FrameFlag.SYN):
                seq = int.from_bytes(frame.data, "big") if len(frame.data) >= 4 else 0
                log.trace("mux.ping_received", seq=seq)
                pong = MuxFrame(
                    version=_PROTO_VERSION,
                    frame_type=FrameType.PING,
                    flags=int(FrameFlag.ACK),
                    stream_id=0,
                    data=frame.data,
                )
                await self._send_frame(pong)
                log.trace("mux.pong_sent", seq=seq)
            else:
                seq = int.from_bytes(frame.data, "big") if len(frame.data) >= 4 else 0
                log.trace("mux.pong_received", seq=seq)
            return

        sid = frame.stream_id

        if frame.has_flag(FrameFlag.SYN) and sid not in self._streams:
            # New inbound stream
            log.debug("mux.stream_accept", stream_id=sid, role="server")
            new_stream = MuxStream(StreamId(sid), self._send_frame)
            self._streams[sid] = new_stream
            await self._accept_ch_send.send(new_stream)
            return

        stream = self._streams.get(sid)
        if stream is None:
            log.debug("mux.unknown_stream_id", stream_id=sid, frame_type=frame.frame_type.name)
            return  # Unknown stream — ignore (already closed)

        if frame.has_flag(FrameFlag.RST):
            log.debug("mux.stream_rst", stream_id=sid)
            stream._remote_closed()
            del self._streams[sid]
            return

        if frame.data:
            log.trace("mux.data_frame", stream_id=sid, data_len=len(frame.data))
            await stream._deliver(frame.data)

        if frame.has_flag(FrameFlag.FIN):
            log.debug("mux.stream_fin", stream_id=sid)
            stream._remote_closed()

    async def _send_frame(self, frame: MuxFrame) -> None:
        log.trace(
            "mux.frame_sent",
            frame_type=frame.frame_type.name,
            stream_id=frame.stream_id,
            flags=frame.flags,
            data_len=len(frame.data),
        )
        async with self._send_lock:
            await self._transport.send(frame.to_bytes())
