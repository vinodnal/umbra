"""Binary encoders for social-media transports.

Social media platforms have varying constraints on what data can be sent:
  - WhatsApp text messages: text-safe encoding needed
  - WhatsApp file attachments: raw bytes OK (MIME obfuscation)
  - Messenger / Instagram: similar to WhatsApp text

We support four encoders:
  base65536   — Unicode-based 16-bit encoding (best for WhatsApp text msgs, ~50% overhead)
  base2048    — Unicode encoding using 2048 safe codepoints (~45% overhead)
  base64      — Standard base64 (URL-safe, no padding) — max compatibility
  file_attach — Prepend a fake file header (JPEG/PDF) and send as a document
"""

from __future__ import annotations

import base64 as _b64
import struct
from typing import Protocol, runtime_checkable


@runtime_checkable
class Encoder(Protocol):
    """Binary-to-portable-text (or file) encoder/decoder protocol."""

    name: str

    def encode(self, data: bytes) -> bytes:
        """Encode binary data → representation safe for the target platform."""
        ...

    def decode(self, data: bytes) -> bytes:
        """Decode representation back to original binary data."""
        ...


# ─── Base64 ────────────────────────────────────────────────────────────────────


class Base64Encoder:
    """URL-safe base64 without padding."""

    name = "base64"

    def encode(self, data: bytes) -> bytes:
        return _b64.urlsafe_b64encode(data).rstrip(b"=")

    def decode(self, data: bytes) -> bytes:
        # Re-add padding
        pad = (4 - len(data) % 4) % 4
        return _b64.urlsafe_b64decode(data + b"=" * pad)


# ─── Base65536 ─────────────────────────────────────────────────────────────────
# Packs 2 bytes of data into 1 Unicode codepoint from the supplementary
# multilingual plane. Messages look like Unicode text — invisible to casual
# inspection by platform staff. Each byte-pair → codepoint in U+10000..U+1FEFF.
# For odd-length payloads the last byte uses a different block (U+20000..U+200FF).

_BASE65536_BLOCK = 0x10000  # 16 bits per code point (pairs)
_BASE65536_TAIL_BLOCK = 0x20000  # 8 bits per code point (final byte in odd-length)


class Base65536Encoder:
    """Unicode base-65536 encoding (2 bytes per supplementary codepoint)."""

    name = "base65536"

    def encode(self, data: bytes) -> bytes:
        codepoints: list[int] = []
        i = 0
        while i + 1 <= len(data) - 1:
            # Even pair: pack two bytes into one BMP codepoint
            value = (data[i] << 8) | data[i + 1]
            codepoints.append(_BASE65536_BLOCK + value)
            i += 2
        if i < len(data):
            # Odd final byte — use the tail block
            codepoints.append(_BASE65536_TAIL_BLOCK + data[i])
        return "".join(chr(cp) for cp in codepoints).encode("utf-8")

    def decode(self, data: bytes) -> bytes:
        text = data.decode("utf-8")
        result = bytearray()
        for char in text:
            cp = ord(char)
            if _BASE65536_BLOCK <= cp < _BASE65536_BLOCK + 0x10000:
                val = cp - _BASE65536_BLOCK
                result.append((val >> 8) & 0xFF)
                result.append(val & 0xFF)
            elif _BASE65536_TAIL_BLOCK <= cp < _BASE65536_TAIL_BLOCK + 0x100:
                result.append(cp - _BASE65536_TAIL_BLOCK)
            else:
                raise ValueError(f"Unexpected codepoint U+{cp:04X} in base65536 stream")
        return bytes(result)


# ─── Base2048 ──────────────────────────────────────────────────────────────────
# Encodes 11 bits per Unicode codepoint from a curated list of 2048 safe
# codepoints (Latin, Greek, Cyrillic, etc.) that pass through all platforms.
# Falls back to latin-supplement block for simplicity here.

_BASE2048_OFFSET = 0x100  # Start at U+0100 (Latin Extended-A) — all 2048 safe


class Base2048Encoder:
    """Unicode base-2048 encoding (11 bits per codepoint)."""

    name = "base2048"

    _BITS = 11
    _MOD = 1 << _BITS  # 2048

    def encode(self, data: bytes) -> bytes:
        if not data:
            return b""

        # Convert bytes → big integer → extract 11-bit chunks
        num = int.from_bytes(data, "big")
        bit_len = len(data) * 8

        # Pad to a multiple of 11 bits
        remainder = bit_len % self._BITS
        pad_bits = (self._BITS - remainder) % self._BITS
        num <<= pad_bits
        total_bits = bit_len + pad_bits

        codepoints: list[int] = []
        n_chunks = total_bits // self._BITS
        for _ in range(n_chunks):
            chunk = num & (self._MOD - 1)
            codepoints.append(chunk + _BASE2048_OFFSET)
            num >>= self._BITS

        # Prepend pad_bits (0..10) as the very first codepoint
        codepoints.append(pad_bits + _BASE2048_OFFSET)
        codepoints.reverse()
        return "".join(chr(cp) for cp in codepoints).encode("utf-8")

    def decode(self, data: bytes) -> bytes:
        if not data:
            return b""
        text = data.decode("utf-8")
        codepoints = [ord(c) - _BASE2048_OFFSET for c in text]
        if any(cp < 0 or cp >= self._MOD for cp in codepoints):
            raise ValueError("Invalid codepoint in base2048 stream")

        pad_bits = codepoints[0]
        chunks = codepoints[1:]

        num = 0
        for cp in chunks:
            num = (num << self._BITS) | cp

        # Remove padding bits
        num >>= pad_bits

        total_bits = len(chunks) * self._BITS - pad_bits
        byte_len = total_bits // 8
        if byte_len == 0:
            return b""
        return num.to_bytes(byte_len, "big")


# ─── File attachment encoder ───────────────────────────────────────────────────
# Wraps raw bytes in a fake JPEG header so the platform treats it as an image.
# A length-prefix header (8 bytes) is prepended to recover the original payload.
#
# Format:  MAGIC (8 bytes)  | payload_len (4 bytes big-endian) | payload | JPEG_HEADER

_FAKE_JPEG_HEADER = bytes(
    [
        0xFF,
        0xD8,
        0xFF,
        0xE0,
        0x00,
        0x10,
        0x4A,
        0x46,
        0x49,
        0x46,
        0x00,
        0x01,
        0x01,
        0x00,
        0x00,
        0x01,
    ]
)
_FILE_ATTACH_MAGIC = b"UMBRA\x01\x00\x00"


class FileAttachmentEncoder:
    """Wraps payload as a fake JPEG attachment (bypasses text-inspection)."""

    name = "file_attachment"

    def encode(self, data: bytes) -> bytes:
        length_header = struct.pack(">I", len(data))
        return _FAKE_JPEG_HEADER + _FILE_ATTACH_MAGIC + length_header + data

    def decode(self, data: bytes) -> bytes:
        magic_start = len(_FAKE_JPEG_HEADER)
        magic_end = magic_start + len(_FILE_ATTACH_MAGIC)
        # Check magic bytes first — needs fewer bytes and gives a clearer error
        if len(data) < magic_end or data[magic_start:magic_end] != _FILE_ATTACH_MAGIC:
            raise ValueError("File attachment does not contain Umbra magic bytes")
        header_len = magic_end + 4
        if len(data) < header_len:
            raise ValueError("File attachment too short to contain Umbra header")
        payload_len = struct.unpack(">I", data[magic_end : magic_end + 4])[0]
        payload = data[header_len : header_len + payload_len]
        if len(payload) != payload_len:
            raise ValueError(
                f"Truncated file attachment: expected {payload_len}, got {len(payload)}"
            )
        return payload


# ─── Registry ──────────────────────────────────────────────────────────────────

_ENCODERS: dict[str, Encoder] = {
    enc.name: enc
    for enc in [
        Base64Encoder(),
        Base65536Encoder(),
        Base2048Encoder(),
        FileAttachmentEncoder(),
    ]
    if isinstance(enc, Encoder)
}


def get_encoder(name: str) -> Encoder:
    """Look up an encoder by name. Raises ``KeyError`` for unknown names."""
    try:
        return _ENCODERS[name]
    except KeyError:
        available = ", ".join(sorted(_ENCODERS))
        raise KeyError(f"Unknown encoder {name!r}. Available: {available}") from None
