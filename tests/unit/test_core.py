"""Unit tests for umbra-core."""

from __future__ import annotations

from typing import ClassVar

import pytest

# ─── encoding ──────────────────────────────────────────────────────────────────


class TestEncoding:
    PAYLOADS: ClassVar[list[bytes]] = [
        b"",
        b"\x00",
        b"hello world",
        b"\xff\xfe\x00\x01",
        bytes(range(256)),
        b"A" * 1000,
    ]

    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_base64_roundtrip(self, payload: bytes) -> None:
        from umbra.core.encoding import Base64Encoder

        enc = Base64Encoder()
        assert enc.decode(enc.encode(payload)) == payload

    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_base65536_roundtrip(self, payload: bytes) -> None:
        from umbra.core.encoding import Base65536Encoder

        enc = Base65536Encoder()
        assert enc.decode(enc.encode(payload)) == payload

    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_base2048_roundtrip(self, payload: bytes) -> None:
        from umbra.core.encoding import Base2048Encoder

        enc = Base2048Encoder()
        assert enc.decode(enc.encode(payload)) == payload

    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_file_attachment_roundtrip(self, payload: bytes) -> None:
        from umbra.core.encoding import FileAttachmentEncoder

        enc = FileAttachmentEncoder()
        assert enc.decode(enc.encode(payload)) == payload

    def test_get_encoder_valid(self) -> None:
        from umbra.core.encoding import get_encoder

        for name in ("base64", "base65536", "base2048", "file_attachment"):
            enc = get_encoder(name)
            assert enc.name == name

    def test_get_encoder_invalid(self) -> None:
        from umbra.core.encoding import get_encoder

        with pytest.raises(KeyError, match="Unknown encoder"):
            get_encoder("nonexistent")

    def test_base65536_is_unicode(self) -> None:
        from umbra.core.encoding import Base65536Encoder

        enc = Base65536Encoder()
        encoded = enc.encode(b"hello")
        # Should decode to a unicode string without errors
        text = encoded.decode("utf-8")
        assert len(text) > 0

    def test_base65536_odd_length(self) -> None:
        from umbra.core.encoding import Base65536Encoder

        enc = Base65536Encoder()
        payload = b"\xab"  # single byte (odd length)
        assert enc.decode(enc.encode(payload)) == payload

    def test_file_attachment_bad_magic(self) -> None:
        from umbra.core.encoding import FileAttachmentEncoder

        enc = FileAttachmentEncoder()
        with pytest.raises(ValueError, match="magic bytes"):
            enc.decode(b"\xff\xd8\xff\xe0" + b"\x00" * 20)


# ─── framing ───────────────────────────────────────────────────────────────────


class TestFraming:
    def test_encode_decode_roundtrip(self) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        msg = {"type": "data", "stream_id": 1, "data": b"hello"}
        dec.feed(enc.encode(msg))
        decoded = next(dec)
        assert decoded["type"] == "data"
        assert decoded["stream_id"] == 1
        assert decoded["data"] == b"hello"

    def test_multiple_frames(self) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        messages = [{"n": i} for i in range(10)]
        for m in messages:
            dec.feed(enc.encode(m))
        decoded = list(dec)
        assert len(decoded) == 10
        for i, d in enumerate(decoded):
            assert d["n"] == i

    def test_partial_feed(self) -> None:
        from umbra.core.framing import FrameDecoder, FrameEncoder

        enc = FrameEncoder()
        dec = FrameDecoder()
        frame = enc.encode({"x": 42})
        half = len(frame) // 2
        dec.feed(frame[:half])
        with pytest.raises(StopIteration):
            next(dec)
        dec.feed(frame[half:])
        decoded = next(dec)
        assert decoded["x"] == 42

    def test_padding_applied(self) -> None:
        from umbra.core.framing import FrameEncoder

        enc = FrameEncoder()
        frame = enc.encode({"v": 1})
        # Frame: 4-byte length + padded payload. Length must be a power-of-2 bucket
        import struct

        length = struct.unpack_from(">I", frame)[0]
        buckets = [64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]
        assert length in buckets


# ─── crypto ────────────────────────────────────────────────────────────────────


class TestCrypto:
    def test_keypair_generate(self) -> None:
        from umbra.core.crypto import KeyPair

        kp = KeyPair.generate()
        assert len(kp.public) == 32
        assert len(kp.private) == 32
        assert kp.public != kp.private

    def test_keypair_from_private(self) -> None:
        from umbra.core.crypto import KeyPair

        kp1 = KeyPair.generate()
        kp2 = KeyPair.from_private_bytes(kp1.private)
        assert kp1.public == kp2.public

    def test_keypair_fingerprint(self) -> None:
        from umbra.core.crypto import KeyPair

        kp = KeyPair.generate()
        fp = kp.fingerprint
        assert len(fp) == 16
        assert all(c in "0123456789abcdef" for c in fp)

    def test_noise_session_encrypt_decrypt(self) -> None:
        import os

        from umbra.core.crypto import NoiseSession

        k = os.urandom(32)
        s = NoiseSession(send_key=k, recv_key=k)
        plaintext = b"secret message"
        ct = s.encrypt(plaintext)
        # Nonces diverged — need a fresh session to decrypt
        s2 = NoiseSession(send_key=k, recv_key=k, recv_nonce=0)
        # Encrypt incremented send_nonce to 1 — recv should use nonce 0
        s2.recv_nonce = 0
        assert s2.decrypt(ct) == plaintext

    def test_noise_handshake_full(self) -> None:
        from umbra.core.crypto import HandshakeState, KeyPair

        init_kp = KeyPair.generate()
        resp_kp = KeyPair.generate()

        # Initiator
        init_hs = HandshakeState.initiator(init_kp, resp_kp.public)
        msg1 = init_hs.write_message()

        # Responder
        resp_hs = HandshakeState.responder(resp_kp)
        resp_hs.read_message(msg1)
        msg2 = resp_hs.write_message()

        # Initiator finishes
        init_hs.read_message(msg2)

        init_session = init_hs.finalize()
        resp_session = resp_hs.finalize()

        # Cross-encrypt/decrypt
        ct = init_session.encrypt(b"ping")
        assert resp_session.decrypt(ct) == b"ping"

        ct2 = resp_session.encrypt(b"pong")
        assert init_session.decrypt(ct2) == b"pong"

    def test_keypair_save_load(self, tmp_path: pytest.TempPathFactory) -> None:
        from umbra.core.crypto import KeyPair

        kp = KeyPair.generate()
        path = tmp_path / "umbra.key"  # type: ignore[operator]
        kp2 = kp.generate_and_save(path)
        kp3 = KeyPair.load(path)
        assert kp2.public == kp3.public


# ─── registry ──────────────────────────────────────────────────────────────────


class TestRegistry:
    def test_register_and_get(self) -> None:
        from umbra.core.registry import TransportRegistry

        class FakeTransport:
            pass

        reg = TransportRegistry()
        reg.register("fake", FakeTransport)
        assert reg.get("fake") is FakeTransport

    def test_create(self) -> None:
        from umbra.core.registry import TransportRegistry

        class FakeTransport:
            def __init__(self, host: str = "") -> None:
                self.host = host

        reg = TransportRegistry()
        reg.register("fake", FakeTransport)
        inst = reg.create("fake", host="example.com")
        assert inst.host == "example.com"

    def test_not_found(self) -> None:
        from umbra.common.errors import TransportNotFoundError
        from umbra.core.registry import TransportRegistry

        reg = TransportRegistry()
        with pytest.raises(TransportNotFoundError):
            reg.get("nonexistent")

    def test_available(self) -> None:
        from umbra.core.registry import TransportRegistry

        reg = TransportRegistry()
        reg.register("b-transport", object)
        reg.register("a-transport", object)
        available = reg.available()
        assert available == sorted(available)
        assert "a-transport" in available
        assert "b-transport" in available
