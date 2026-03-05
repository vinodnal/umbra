"""DNS subdomain encoding helpers.

DNS labels are case-insensitive and limited to 63 characters.
This module provides base32hex (RFC 4648 §7) encoding/decoding that
produces a label-safe alphabet (``[0-9a-v]``, no padding).

    max_chunk_bytes = 35   → 56 base32hex chars ≤ 63 label limit

Usage::

    from umbra.transport.dns.encoding import encode_label, decode_label, fragment_payload

    # Encode up to 35 raw bytes into a single DNS label (≤63 chars)
    label = encode_label(b"hello world")   # "d1jprv3f41dpxg..."

    # Round-trip
    assert decode_label(label) == b"hello world"

    # Fragment a larger payload into label-safe chunks
    labels = fragment_payload(b"A" * 200)  # list of labels, each ≤63 chars
"""

from __future__ import annotations

import base64

# Maximum raw bytes that produce ≤63 base32hex chars without padding.
# base32hex: every 5 bytes → 8 chars  →  35 bytes → 56 chars  (≤63 ✓)
MAX_LABEL_BYTES: int = 35
MAX_LABEL_CHARS: int = 56  # 35 * 8 // 5 = 56


# ───────────────────────────────────────────────────────── public API ──────────

def encode_label(data: bytes) -> str:
    """Encode *data* (≤ MAX_LABEL_BYTES) as a lower-case base32hex string.

    The result is suitable as a single DNS label (≤ 63 chars, no ``=`` padding).

    Raises:
        ValueError: If *data* exceeds MAX_LABEL_BYTES bytes.
    """
    if len(data) > MAX_LABEL_BYTES:
        raise ValueError(
            f"encode_label: payload {len(data)} bytes exceeds limit "
            f"{MAX_LABEL_BYTES} bytes"
        )
    return _b32enc(data)


def decode_label(label: str) -> bytes:
    """Decode a lower-case base32hex label back to raw bytes."""
    return _b32dec(label)


def fragment_payload(data: bytes) -> list[str]:
    """Split *data* into ≤ MAX_LABEL_BYTES chunks and encode each as a label.

    Returns:
        List of label strings, each ≤ MAX_LABEL_CHARS characters.
    """
    labels: list[str] = []
    for i in range(0, len(data) or 1, MAX_LABEL_BYTES):
        chunk = data[i : i + MAX_LABEL_BYTES]
        labels.append(_b32enc(chunk))
    return labels


def reassemble_fragments(labels: list[str]) -> bytes:
    """Decode and concatenate a list of fragment labels."""
    return b"".join(_b32dec(lbl) for lbl in labels)


# ─────────────────────────────────────────────────────── internal helpers ──────

def _b32enc(data: bytes) -> str:
    """Lower-case base32hex encoding, no padding."""
    return base64.b32hexencode(data).decode().lower().rstrip("=")


def _b32dec(s: str) -> bytes:
    """Decode a lower- or upper-case base32hex string (auto-pads)."""
    s = s.upper()
    pad = (8 - len(s) % 8) % 8
    return base64.b32hexdecode(s + "=" * pad)


__all__ = [
    "MAX_LABEL_BYTES",
    "MAX_LABEL_CHARS",
    "encode_label",
    "decode_label",
    "fragment_payload",
    "reassemble_fragments",
]
