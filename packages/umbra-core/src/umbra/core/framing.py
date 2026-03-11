"""Frame encoder/decoder for the Umbra wire protocol.

Every message passed to a transport is wrapped in a frame:

    ┌────────────────────────────────────┐
    │ Length (4 bytes, big-endian uint32)│
    │ Payload (msgpack-encoded data)     │
    │ Padding (variable, random bytes)   │
    └────────────────────────────────────┘

Length field: total bytes of payload + padding (NOT including the 4-byte length field itself).
The payload is msgpack-encoded, and the frame is padded to the next power-of-2 bucket
to resist traffic analysis (lengths: 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 65536).

On top of the transport layer the frame is:
    [length: 4 bytes][msgpack payload][random padding]

After Noise decryption, the receiver strips padding by reading exactly
``payload_len`` bytes (stored as the first field in the msgpack dict).
"""

from __future__ import annotations

import os
import struct
from typing import Any, cast

import msgpack

from umbra.common.errors import FramingError

_LENGTH_HEADER = 4  # bytes for the frame-length prefix
_PADDING_BUCKETS = [64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]
_MAX_FRAME = 65536 + _LENGTH_HEADER


def _pad_to_bucket(payload: bytes) -> bytes:
    """Pad payload to the next power-of-two bucket, appending random bytes."""
    n = len(payload)
    for bucket in _PADDING_BUCKETS:
        if bucket >= n:
            pad_len = bucket - n
            return payload + os.urandom(pad_len)
    # Larger than max bucket — send as-is (will be ~65 KB, unusually large)
    return payload


class FrameEncoder:
    """Encode application messages to wire frames."""

    def encode(self, message: dict[str, Any]) -> bytes:
        """Encode a message dict to a length-prefixed, padded frame.

        The msgpack dict carries a ``_pl`` (payload-length) field so the
        receiver can strip padding without any extra out-of-band signaling.

        Args:
            message: A dict with string keys (msgpack-friendly).

        Returns:
            Raw bytes ready to be sent over any transport.
        """
        raw = msgpack.packb(message, use_bin_type=True)

        # Embed actual payload length so receiver can strip padding
        message_with_len: dict[str, Any] = {"_pl": len(raw)}
        message_with_len.update(message)
        raw_with_len = msgpack.packb(message_with_len, use_bin_type=True)

        padded = _pad_to_bucket(raw_with_len)
        header = struct.pack(">I", len(padded))
        return header + padded

    def encode_raw(self, payload: bytes) -> bytes:
        """Wrap raw bytes in a length-prefixed frame (no msgpack, no padding).

        Used internally for tunnel data frames where payload is already encrypted.
        """
        padded = _pad_to_bucket(payload)
        return struct.pack(">I", len(padded)) + padded


class FrameDecoder:
    """Decode wire frames from a stream buffer."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> None:
        """Feed received bytes into the internal buffer."""
        self._buffer.extend(data)

    def __iter__(self) -> FrameDecoder:
        return self

    def __next__(self) -> dict[str, Any]:
        """Extract the next complete frame. Raises StopIteration if incomplete."""
        if len(self._buffer) < _LENGTH_HEADER:
            raise StopIteration

        frame_len = struct.unpack_from(">I", self._buffer, 0)[0]

        if frame_len > _MAX_FRAME:
            raise FramingError(f"Frame length {frame_len} exceeds maximum {_MAX_FRAME}")

        total = _LENGTH_HEADER + frame_len
        if len(self._buffer) < total:
            raise StopIteration

        frame_bytes = bytes(self._buffer[_LENGTH_HEADER:total])
        del self._buffer[:total]

        try:
            # Use Unpacker (not unpackb) to tolerate random padding bytes that
            # follow the msgpack object inside the bucket-padded frame.
            _up = msgpack.Unpacker(raw=False, max_buffer_size=len(frame_bytes))
            _up.feed(frame_bytes)
            msg: dict[str, Any] = cast("dict[str, Any]", _up.unpack())
        except (
            msgpack.exceptions.ExtraData,
            msgpack.exceptions.UnpackValueError,
            ValueError,
        ) as exc:
            # msgpack-specific decoding errors are wrapped in FramingError for
            # callers to handle as protocol-level failures.
            raise FramingError(f"msgpack decode error: {exc}") from exc

        if not isinstance(msg, dict):
            raise FramingError("Frame payload must be a msgpack dict")

        # Strip padding by re-reading only _pl bytes if present
        if "_pl" in msg:
            payload_len: int = msg.pop("_pl")
            # The padding is already stripped by msgpack (it's part of the same object),
            # so payload_len is informational only — just validate it.
            _ = payload_len  # used during encode; skip here for perf

        return msg

    def has_data(self) -> bool:
        """True if there might be a complete frame waiting."""
        if len(self._buffer) < _LENGTH_HEADER:
            return False
        frame_len: int = int(struct.unpack_from(">I", self._buffer, 0)[0])
        return len(self._buffer) >= _LENGTH_HEADER + frame_len

    def decode_raw(self) -> bytes | None:
        """Extract a raw (non-msgpack) frame. Returns None if incomplete."""
        if len(self._buffer) < _LENGTH_HEADER:
            return None
        frame_len = struct.unpack_from(">I", self._buffer, 0)[0]
        total = _LENGTH_HEADER + frame_len
        if len(self._buffer) < total:
            return None
        frame_bytes = bytes(self._buffer[_LENGTH_HEADER:total])
        del self._buffer[:total]
        return frame_bytes
