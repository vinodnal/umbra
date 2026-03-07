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

    def test_load_failure_raises_transport_error(self) -> None:
        """Loading a transport from an invalid entry point raises TransportError."""
        from umbra.common.errors import TransportError
        from umbra.core.registry import TransportRegistry

        reg = TransportRegistry()
        # Manually inject a bad entry point value
        reg._discovered = {"bad": "not.a.valid.module:BadClass"}
        with pytest.raises(TransportError):
            reg.get("bad")

    def test_register_overwrites(self) -> None:
        from umbra.core.registry import TransportRegistry

        class V1:
            pass

        class V2:
            pass

        reg = TransportRegistry()
        reg.register("t", V1)
        reg.register("t", V2)
        assert reg.get("t") is V2


# ─── MuxFrame ──────────────────────────────────────────────────────────────────


class TestMuxFrame:
    def test_to_bytes_roundtrip_data_frame(self) -> None:
        from umbra.core.mux import FrameFlag, FrameType, MuxFrame

        frame = MuxFrame(
            version=0,
            frame_type=FrameType.DATA,
            flags=int(FrameFlag.SYN),
            stream_id=42,
            data=b"hello",
        )
        raw = frame.to_bytes()
        assert len(raw) == 12 + 5  # header + payload

        parsed, data_len = MuxFrame.from_header(raw[:12])
        assert parsed.frame_type == FrameType.DATA
        assert parsed.flags == int(FrameFlag.SYN)
        assert parsed.stream_id == 42
        assert data_len == 5

    def test_flag_checker_syn(self) -> None:
        from umbra.core.mux import FrameFlag, FrameType, MuxFrame

        frame = MuxFrame(
            version=0, frame_type=FrameType.DATA, flags=int(FrameFlag.SYN), stream_id=1
        )
        assert frame.has_flag(FrameFlag.SYN)
        assert not frame.has_flag(FrameFlag.FIN)

    def test_flag_checker_combined_flags(self) -> None:
        from umbra.core.mux import FrameFlag, FrameType, MuxFrame

        flags = int(FrameFlag.SYN) | int(FrameFlag.ACK)
        frame = MuxFrame(version=0, frame_type=FrameType.DATA, flags=flags, stream_id=1)
        assert frame.has_flag(FrameFlag.SYN)
        assert frame.has_flag(FrameFlag.ACK)
        assert not frame.has_flag(FrameFlag.FIN)
        assert not frame.has_flag(FrameFlag.RST)

    def test_from_header_wrong_version_raises(self) -> None:
        import struct

        from umbra.common.errors import ProtocolError
        from umbra.core.mux import MuxFrame

        # Build header with version=1 (unsupported)
        bad_header = struct.pack(">BBHI", 1, 0, 0, 1) + struct.pack(">I", 0)
        with pytest.raises(ProtocolError, match="version"):
            MuxFrame.from_header(bad_header)

    def test_from_header_too_short_raises(self) -> None:
        from umbra.common.errors import ProtocolError
        from umbra.core.mux import MuxFrame

        with pytest.raises(ProtocolError):
            MuxFrame.from_header(b"\x00" * 4)

    def test_to_bytes_no_data(self) -> None:
        from umbra.core.mux import FrameType, MuxFrame

        frame = MuxFrame(version=0, frame_type=FrameType.PING, flags=0, stream_id=0)
        raw = frame.to_bytes()
        assert len(raw) == 12  # header only

    def test_go_away_frame(self) -> None:
        from umbra.core.mux import FrameType, MuxFrame

        frame = MuxFrame(version=0, frame_type=FrameType.GO_AWAY, flags=0, stream_id=0)
        raw = frame.to_bytes()
        parsed, _ = MuxFrame.from_header(raw[:12])
        assert parsed.frame_type == FrameType.GO_AWAY


# ─── PTEnvironment ─────────────────────────────────────────────────────────────


class TestPTEnvironment:
    def test_defaults_when_no_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.core.pt import PTEnvironment

        for var in (
            "TOR_PT_MANAGED_TRANSPORT_VER",
            "TOR_PT_STATE_LOCATION",
            "TOR_PT_CLIENT_TRANSPORTS",
            "TOR_PT_SERVER_TRANSPORTS",
            "TOR_PT_SERVER_BINDADDR",
            "TOR_PT_ORPORT",
            "TOR_PT_EXIT_ON_STDIN_CLOSE",
        ):
            monkeypatch.delenv(var, raising=False)

        env = PTEnvironment()
        assert env.version == "2"
        assert env.client_transports == []
        assert env.server_transports == []
        assert env.server_bindaddr == {}
        assert env.is_client is False
        assert env.is_server is False
        assert env.exit_on_stdin_close is False

    def test_client_mode(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.core.pt import PTEnvironment

        monkeypatch.setenv("TOR_PT_CLIENT_TRANSPORTS", "umbra,umbra-tls")
        monkeypatch.delenv("TOR_PT_SERVER_TRANSPORTS", raising=False)
        env = PTEnvironment()
        assert env.client_transports == ["umbra", "umbra-tls"]
        assert env.is_client is True
        assert env.is_server is False

    def test_server_mode(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.core.pt import PTEnvironment

        monkeypatch.setenv("TOR_PT_SERVER_TRANSPORTS", "umbra")
        monkeypatch.setenv("TOR_PT_SERVER_BINDADDR", "umbra-0.0.0.0:9000")
        monkeypatch.setenv("TOR_PT_ORPORT", "127.0.0.1:9001")
        monkeypatch.delenv("TOR_PT_CLIENT_TRANSPORTS", raising=False)
        env = PTEnvironment()
        assert env.server_transports == ["umbra"]
        assert env.server_bindaddr == {"umbra": "0.0.0.0:9000"}
        assert env.orport == "127.0.0.1:9001"
        assert env.is_server is True

    def test_exit_on_stdin_close(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.core.pt import PTEnvironment

        monkeypatch.setenv("TOR_PT_EXIT_ON_STDIN_CLOSE", "1")
        env = PTEnvironment()
        assert env.exit_on_stdin_close is True

    def test_multiple_bindaddrs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from umbra.core.pt import PTEnvironment

        monkeypatch.setenv("TOR_PT_SERVER_BINDADDR", "umbra-0.0.0.0:9000,obfs4-0.0.0.0:9001")
        monkeypatch.delenv("TOR_PT_SERVER_TRANSPORTS", raising=False)
        env = PTEnvironment()
        assert env.server_bindaddr["umbra"] == "0.0.0.0:9000"
        assert env.server_bindaddr["obfs4"] == "0.0.0.0:9001"


# ─── PT helpers ────────────────────────────────────────────────────────────────


class TestPTHelpers:
    def test_pt_cmethod_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_cmethod

        pt_cmethod("umbra", "socks5", "127.0.0.1:1080")
        captured = capsys.readouterr()
        assert captured.out.strip() == "CMETHOD umbra socks5 127.0.0.1:1080"

    def test_pt_cmethod_done_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_cmethod_done

        pt_cmethod_done()
        assert capsys.readouterr().out.strip() == "CMETHODS DONE"

    def test_pt_smethod_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_smethod

        pt_smethod("umbra", "0.0.0.0:9000")
        captured = capsys.readouterr()
        assert captured.out.strip() == "SMETHOD umbra 0.0.0.0:9000"

    def test_pt_smethod_with_extra_args(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_smethod

        pt_smethod("umbra", "0.0.0.0:9000", extra_args="pubkey=abc123")
        captured = capsys.readouterr()
        assert "ARGS:pubkey=abc123" in captured.out

    def test_pt_smethod_done_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_smethod_done

        pt_smethod_done()
        assert capsys.readouterr().out.strip() == "SMETHODS DONE"

    def test_pt_error_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_error

        pt_error("config missing")
        assert "ENV-ERROR" in capsys.readouterr().out

    def test_pt_version_output(self, capsys: pytest.CaptureFixture) -> None:
        from umbra.core.pt import pt_version

        pt_version("2")
        assert capsys.readouterr().out.strip() == "VERSION 2"

    def test_generate_bridge_line(self) -> None:
        import base64

        from umbra.core.pt import generate_bridge_line

        pubkey = b"\xab" * 32
        line = generate_bridge_line("umbra", "203.0.113.1:9000", pubkey)
        assert line.startswith("Bridge umbra 203.0.113.1:9000")
        expected_b64 = base64.b64encode(pubkey).decode()
        assert expected_b64 in line


# ─── BaseTransport ─────────────────────────────────────────────────────────────


class TestBaseTransport:
    def _make_transport(self, tid: str) -> object:
        from umbra.common.types import TransportId
        from umbra.core.transport import BaseTransport

        class ConcreteTransport(BaseTransport):
            async def connect(self, address: str, **kwargs: object) -> None:
                self._on_connected()

            async def accept(self, **kwargs: object) -> ConcreteTransport:
                raise NotImplementedError

            async def send(self, data: bytes) -> None:
                self._ensure_connected()
                self._record_sent(len(data))

            async def recv(self, max_bytes: int = 65535) -> bytes:
                self._ensure_connected()
                return b""

            async def close(self) -> None:
                self._on_disconnected()

        return ConcreteTransport(TransportId(tid))

    def test_initial_not_connected(self) -> None:
        t = self._make_transport("test-transport")
        assert not t.is_connected  # type: ignore[union-attr]

    def test_stats_transport_id(self) -> None:
        t = self._make_transport("test-transport")
        assert str(t.stats.transport_id) == "test-transport"  # type: ignore[union-attr]

    def test_ensure_connected_raises_when_disconnected(self) -> None:
        from umbra.common.errors import TransportDisconnectedError

        t = self._make_transport("t")
        with pytest.raises(TransportDisconnectedError):
            t._ensure_connected()  # type: ignore[union-attr]

    async def test_connect_sets_connected(self) -> None:
        t = self._make_transport("t")
        await t.connect("localhost:80")  # type: ignore[union-attr]
        assert t.is_connected  # type: ignore[union-attr]

    async def test_record_sent_updates_stats(self) -> None:
        t = self._make_transport("t")
        await t.connect("localhost:80")  # type: ignore[union-attr]
        await t.send(b"hello")  # type: ignore[union-attr]
        assert t.stats.bytes_sent == 5  # type: ignore[union-attr]
        assert t.stats.messages_sent == 1  # type: ignore[union-attr]

    async def test_close_marks_disconnected(self) -> None:
        t = self._make_transport("t")
        await t.connect("localhost:80")  # type: ignore[union-attr]
        await t.close()  # type: ignore[union-attr]
        assert not t.is_connected  # type: ignore[union-attr]
