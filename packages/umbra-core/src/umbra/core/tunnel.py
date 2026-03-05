"""High-level tunnel: ties together Noise crypto, mux, and framing.

Client flow:
    TunnelClient.connect(transport)
        → Noise IK handshake (1 RTT)
        → Multiplexer over encrypted channel
        → Each call to open_stream() gives a logical TCP-like byte stream

Server flow:
    TunnelServer.accept(transport)
        → Noise IK handshake
        → Multiplexer
        → Each mux.accept_stream() gives an inbound stream + destination

Wire format for each tunnel data message (after Noise decryption):
    {
        "type": "data" | "connect" | "connected" | "error" | "close",
        "stream_id": int,
        "data": bytes,       # for type=data
        "destination": str,  # for type=connect — "host:port"
        "error": str,        # for type=error
    }
"""

from __future__ import annotations

import anyio

from umbra.common.errors import HandshakeError, ProtocolError
from umbra.common.types import StreamId

from .crypto import HandshakeState, KeyPair, NoiseSession
from .mux import Multiplexer, MuxStream
from .transport import Transport


class TunnelStream:
    """A logical application-level stream inside the tunnel.

    Wraps a ``MuxStream`` with convenient byte-stream semantics.
    """

    def __init__(self, mux_stream: MuxStream, destination: str = "") -> None:
        self._stream = mux_stream
        self.destination = destination

    @property
    def stream_id(self) -> StreamId:
        return self._stream.stream_id

    async def send(self, data: bytes) -> None:
        await self._stream.send(data)

    async def recv(self) -> bytes:
        return await self._stream.recv()

    async def close(self) -> None:
        await self._stream.close()


class TunnelClient:
    """Connect to a Umbra server and multiplex streams through the tunnel."""

    def __init__(self, local_key: KeyPair, server_public_key: bytes) -> None:
        self._local_key = local_key
        self._server_public = server_public_key
        self._session: NoiseSession | None = None
        self._transport: Transport | None = None
        self._mux: Multiplexer | None = None

    async def connect(self, transport: Transport) -> None:
        """Perform Noise IK handshake over ``transport`` and start the mux.

        Args:
            transport: Already-connected transport (``transport.is_connected`` must be True).
        """
        if not transport.is_connected:
            raise ProtocolError("Transport must be connected before starting handshake")

        self._transport = transport

        # ── Noise IK handshake ──────────────────────────────────────────────
        hs = HandshakeState.initiator(self._local_key, self._server_public)

        msg1 = hs.write_message()
        await transport.send(_frame_handshake(msg1))

        raw2 = await transport.recv()
        msg2 = _unframe_handshake(raw2)
        hs.read_message(msg2)

        self._session = hs.finalize()

        # ── Wrap transport in encrypted channel ─────────────────────────────
        encrypted_transport = _EncryptedTransport(transport, self._session)
        self._mux = Multiplexer(encrypted_transport, is_client=True)

    async def open_stream(self, destination: str) -> TunnelStream:
        """Open a new stream to ``destination`` ('host:port')."""
        if self._mux is None:
            raise ProtocolError("Not connected — call connect() first")
        mux_stream = await self._mux.open_stream()
        # Send connect request
        await mux_stream.send(f"CONNECT {destination}\r\n".encode())
        # Wait for acknowledgement
        ack = await mux_stream.recv()
        if not ack.startswith(b"OK"):
            raise ProtocolError(f"Server rejected connect to {destination!r}: {ack!r}")
        return TunnelStream(mux_stream, destination)

    async def ping(self) -> None:
        """Send a mux-level PING keepalive."""
        if self._mux:
            await self._mux.ping()

    async def close(self) -> None:
        if self._mux:
            await self._mux.close()
        if self._transport:
            await self._transport.close()


class TunnelServer:
    """Accept tunnel connections from Umbra clients."""

    def __init__(self, local_key: KeyPair, allowed_keys: set[bytes] | None = None) -> None:
        """
        Args:
            local_key: Server's long-term key pair.
            allowed_keys: Set of allowed client public keys. If None, all clients accepted.
        """
        self._local_key = local_key
        self._allowed_keys = allowed_keys

    async def accept(self, transport: Transport) -> "TunnelServerSession":
        """Complete Noise handshake with a newly-accepted transport connection.

        Returns a ``TunnelServerSession`` that yields inbound streams.
        """
        hs = HandshakeState.responder(self._local_key)

        raw1 = await transport.recv()
        msg1 = _unframe_handshake(raw1)
        hs.read_message(msg1)

        # Check client key authorisation
        client_pub = hs._remote_static_public_received
        if self._allowed_keys is not None and client_pub not in self._allowed_keys:
            from umbra.common.utils import key_fingerprint
            fp = key_fingerprint(client_pub) if client_pub else "unknown"
            raise HandshakeError(f"Client key not authorised: {fp}")

        msg2 = hs.write_message()
        await transport.send(_frame_handshake(msg2))

        session = hs.finalize()
        encrypted_transport = _EncryptedTransport(transport, session)
        mux = Multiplexer(encrypted_transport, is_client=False)
        return TunnelServerSession(mux, transport, session, client_public=client_pub)


class TunnelServerSession:
    """Active server-side tunnel session with one authenticated client."""

    def __init__(
        self,
        mux: Multiplexer,
        transport: Transport,
        session: NoiseSession,
        client_public: bytes | None,
    ) -> None:
        self._mux = mux
        self._transport = transport
        self._session = session
        self.client_public = client_public

    async def accept_stream(self) -> tuple[MuxStream, str]:
        """Wait for the next inbound stream.

        Returns:
            (MuxStream, destination): where destination is the requested "host:port".
        """
        stream = await self._mux.accept_stream()
        # Read connect request
        req_line = await stream.recv()
        destination = _parse_connect(req_line)
        await stream.send(b"OK\r\n")
        return stream, destination

    async def run(self) -> None:
        """Drive the mux read loop. Call in a background task."""
        await self._mux.run()

    async def close(self) -> None:
        await self._mux.close()
        await self._transport.close()


# ─── Internal helpers ──────────────────────────────────────────────────────────

_HANDSHAKE_LENGTH_BYTES = 4


def _frame_handshake(msg: bytes) -> bytes:
    import struct
    return struct.pack(">I", len(msg)) + msg


def _unframe_handshake(raw: bytes) -> bytes:
    import struct
    if len(raw) < _HANDSHAKE_LENGTH_BYTES:
        raise HandshakeError("Truncated handshake message")
    length = struct.unpack_from(">I", raw)[0]
    payload = raw[_HANDSHAKE_LENGTH_BYTES:]
    if len(payload) < length:
        raise HandshakeError(
            f"Handshake message incomplete: expected {length} bytes, got {len(payload)}"
        )
    return payload[:length]


def _parse_connect(req: bytes) -> str:
    """Parse 'CONNECT host:port\\r\\n' → 'host:port'."""
    text = req.decode("ascii", errors="replace").strip()
    if text.startswith("CONNECT "):
        return text[len("CONNECT "):]
    raise ProtocolError(f"Expected CONNECT request, got: {text!r}")


class _EncryptedTransport:
    """Wraps a Transport + NoiseSession to present an encrypted Transport interface."""

    def __init__(self, inner: Transport, session: NoiseSession) -> None:
        self._inner = inner
        self._session = session

    async def send(self, data: bytes) -> None:
        ct = self._session.encrypt(data)
        import struct
        framed = struct.pack(">I", len(ct)) + ct
        await self._inner.send(framed)

    async def recv(self, max_bytes: int = 65535) -> bytes:
        import struct
        header = await self._inner.recv(max_bytes=4)
        if len(header) < 4:
            return b""
        length = struct.unpack_from(">I", header)[0]
        ct = await self._inner.recv(max_bytes=length)
        if len(ct) < length:
            return b""
        return self._session.decrypt(ct)

    async def close(self) -> None:
        await self._inner.close()

    @property
    def transport_id(self) -> object:
        return self._inner.transport_id

    @property
    def is_connected(self) -> bool:
        return self._inner.is_connected
