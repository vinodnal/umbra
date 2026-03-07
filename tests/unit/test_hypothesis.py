"""Property-based tests using Hypothesis for core protocol invariants.

Tests the crypto and framing layers with randomly generated inputs to catch
edge cases that parametrised examples might miss.
"""

from __future__ import annotations

import struct

from hypothesis import given, settings
from hypothesis import strategies as st

# ─── Framing round-trip properties ─────────────────────────────────────────────


class TestFramingProperties:
    """Property: encode→decode always returns the original message."""

    @given(data=st.binary(min_size=0, max_size=4096))
    @settings(max_examples=200, deadline=None)
    def test_any_bytes_payload_roundtrip(self, data: bytes) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        msg = {"type": "data", "payload": data}
        dec.feed(enc.encode(msg))
        decoded = next(dec)
        assert decoded["type"] == "data"
        assert decoded["payload"] == data

    @given(
        n=st.integers(min_value=1, max_value=20),
        items=st.lists(
            st.fixed_dictionaries({"v": st.integers(min_value=0, max_value=2**32 - 1)}),
            min_size=1,
            max_size=20,
        ),
    )
    def test_multiple_frames_ordering(self, n: int, items: list[dict]) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        buf = b"".join(enc.encode(m) for m in items)
        dec.feed(buf)
        decoded = list(dec)
        assert len(decoded) == len(items)
        for orig, got in zip(items, decoded, strict=False):
            assert got["v"] == orig["v"]

    @given(
        data=st.binary(min_size=0, max_size=2048),
        split=st.integers(min_value=0, max_value=100),
    )
    def test_partial_feed_reassembly(self, data: bytes, split: int) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        msg = {"p": data}
        frame = enc.encode(msg)
        split = min(split, len(frame))
        dec.feed(frame[:split])
        dec.feed(frame[split:])
        decoded = next(dec)
        assert decoded["p"] == data

    @given(data=st.binary(min_size=0, max_size=1024))
    def test_padding_bucket_invariant(self, data: bytes) -> None:
        """Padded frame length must be a valid bucket size."""
        from umbra.core.framing import FrameEncoder

        enc = FrameEncoder()
        frame = enc.encode({"d": data})
        length = struct.unpack_from(">I", frame)[0]
        # Minimum bucket is 64; each subsequent bucket doubles
        buckets = {64 << i for i in range(12)}  # 64 … 262144
        assert length in buckets


# ─── Crypto round-trip properties ──────────────────────────────────────────────


class TestCryptoProperties:
    """Property: Noise IK encrypt/decrypt is an identity function."""

    @given(plaintext=st.binary(min_size=0, max_size=8192))
    @settings(max_examples=100)
    def test_encrypt_decrypt_identity(self, plaintext: bytes) -> None:
        from umbra.core.crypto import HandshakeState, KeyPair

        init_kp = KeyPair.generate()
        resp_kp = KeyPair.generate()

        init_hs = HandshakeState.initiator(init_kp, resp_kp.public)
        msg1 = init_hs.write_message()

        resp_hs = HandshakeState.responder(resp_kp)
        resp_hs.read_message(msg1)
        msg2 = resp_hs.write_message()

        init_hs.read_message(msg2)
        init_s = init_hs.finalize()
        resp_s = resp_hs.finalize()

        ct = init_s.encrypt(plaintext)
        assert resp_s.decrypt(ct) == plaintext

    @given(msgs=st.lists(st.binary(min_size=0, max_size=512), min_size=1, max_size=20))
    @settings(max_examples=50)
    def test_nonce_increments_correctly(self, msgs: list[bytes]) -> None:
        """Encrypting multiple messages with the same session succeeds."""
        from umbra.core.crypto import HandshakeState, KeyPair

        init_kp = KeyPair.generate()
        resp_kp = KeyPair.generate()

        init_hs = HandshakeState.initiator(init_kp, resp_kp.public)
        resp_hs = HandshakeState.responder(resp_kp)
        resp_hs.read_message(init_hs.write_message())
        init_hs.read_message(resp_hs.write_message())

        init_s = init_hs.finalize()
        resp_s = resp_hs.finalize()

        for msg in msgs:
            ct = init_s.encrypt(msg)
            assert resp_s.decrypt(ct) == msg


# ─── Encoding properties ────────────────────────────────────────────────────────


class TestEncodingProperties:
    @given(data=st.binary(min_size=0, max_size=2048))
    def test_base64_property(self, data: bytes) -> None:
        from umbra.core.encoding import Base64Encoder

        enc = Base64Encoder()
        assert enc.decode(enc.encode(data)) == data

    @given(data=st.binary(min_size=0, max_size=512))
    def test_base65536_property(self, data: bytes) -> None:
        from umbra.core.encoding import Base65536Encoder

        enc = Base65536Encoder()
        assert enc.decode(enc.encode(data)) == data

    @given(data=st.binary(min_size=0, max_size=512))
    def test_base2048_property(self, data: bytes) -> None:
        from umbra.core.encoding import Base2048Encoder

        enc = Base2048Encoder()
        assert enc.decode(enc.encode(data)) == data

    @given(data=st.binary(min_size=0, max_size=512))
    def test_file_attachment_property(self, data: bytes) -> None:
        from umbra.core.encoding import FileAttachmentEncoder

        enc = FileAttachmentEncoder()
        assert enc.decode(enc.encode(data)) == data

    @given(data=st.binary(min_size=0, max_size=2048))
    def test_all_encoders_are_deterministic(self, data: bytes) -> None:
        """Encoding the same data twice produces the same output."""
        from umbra.core.encoding import Base64Encoder, Base2048Encoder, Base65536Encoder

        for enc_cls in (Base64Encoder, Base2048Encoder, Base65536Encoder):
            enc = enc_cls()
            assert enc.encode(data) == enc.encode(data)


# ─── DNS encoding properties ───────────────────────────────────────────────────


class TestDnsEncodingProperties:
    @given(data=st.binary(min_size=0, max_size=1000))
    def test_fragment_reassemble_property(self, data: bytes) -> None:
        """fragment_payload → reassemble_fragments is always an identity."""
        from umbra.transport.dns.encoding import fragment_payload, reassemble_fragments

        assert reassemble_fragments(fragment_payload(data)) == data

    @given(data=st.binary(min_size=0, max_size=1000))
    def test_all_labels_within_dns_limit(self, data: bytes) -> None:
        """Every fragment label must be ≤ 63 characters."""
        from umbra.transport.dns.encoding import fragment_payload

        for label in fragment_payload(data):
            assert len(label) <= 63

    @given(data=st.binary(min_size=0, max_size=34))
    def test_single_label_roundtrip(self, data: bytes) -> None:
        """For small payloads (≤ MAX_LABEL_BYTES), a single label suffices."""
        from umbra.transport.dns.encoding import MAX_LABEL_BYTES, decode_label, encode_label

        if len(data) <= MAX_LABEL_BYTES:
            assert decode_label(encode_label(data)) == data


# ─── MuxFrame properties ───────────────────────────────────────────────────────


class TestMuxFrameProperties:
    @given(
        stream_id=st.integers(min_value=0, max_value=0x7FFF_FFFF),
        data=st.binary(min_size=0, max_size=512),
    )
    def test_frame_to_bytes_from_header_roundtrip(self, stream_id: int, data: bytes) -> None:
        """Serialising and parsing a MuxFrame header must be lossless."""

        from umbra.core.mux import FrameFlag, FrameType, MuxFrame

        frame = MuxFrame(
            version=0,
            frame_type=FrameType.DATA,
            flags=int(FrameFlag.SYN),
            stream_id=stream_id,
            data=data,
        )
        raw = frame.to_bytes()
        parsed, data_len = MuxFrame.from_header(raw[:12])
        assert parsed.stream_id == stream_id
        assert parsed.frame_type == FrameType.DATA
        assert data_len == len(data)
