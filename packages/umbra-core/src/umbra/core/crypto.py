"""Noise IK key exchange and session encryption for Umbra tunnels.

Protocol: Noise_IK_25519_ChaChaPoly_BLAKE2s
  - 1 RTT (initiator sends static key in the first message)
  - Mutual authentication — both sides verify each other's static X25519 key
  - Forward secrecy via ephemeral DH pairs per session

Key material:
  - Long-term static key pair: X25519 (stored in keys/umbra.key as raw 32-byte private)
  - Per-session ephemeral key pair: X25519 (generated fresh every handshake)

Handshake messages (abbreviated):
  -> e, es, s, ss          (initiator → responder, 96 bytes)
  <- e, ee, se             (responder → initiator, 48 bytes)

After handshake, symmetric encryption uses ChaCha20-Poly1305 with a 64-bit
nonce counter (incremented after each message, little-endian).

All cryptography is done via the `cryptography` library (BoringSSL/OpenSSL backend).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import struct
from typing import NamedTuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.hashes import BLAKE2s, Hash
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from umbra.common.errors import CryptoError, DecryptionError, HandshakeError
from umbra.common.logging import get_logger
from umbra.common.utils import key_fingerprint

log = get_logger(__name__)

# ─── Key management ────────────────────────────────────────────────────────────


class KeyPair(NamedTuple):
    """An X25519 key pair (private + public raw bytes)."""

    private: bytes  # 32 bytes
    public: bytes  # 32 bytes

    @classmethod
    def generate(cls) -> KeyPair:
        """Generate a fresh ephemeral X25519 key pair."""
        priv = X25519PrivateKey.generate()
        pub = priv.public_key()
        return cls(
            private=priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
            public=pub.public_bytes(Encoding.Raw, PublicFormat.Raw),
        )

    @classmethod
    def from_private_bytes(cls, private_bytes: bytes) -> KeyPair:
        """Derive a KeyPair from 32 raw private key bytes."""
        priv = X25519PrivateKey.from_private_bytes(private_bytes)
        pub = priv.public_key()
        return cls(
            private=private_bytes,
            public=pub.public_bytes(Encoding.Raw, PublicFormat.Raw),
        )

    @classmethod
    def load(cls, path: str | Path) -> KeyPair:
        """Load a key pair from a file containing raw 32-byte private key."""
        data = Path(path).read_bytes()
        if len(data) != 32:
            raise CryptoError(f"Key file {path!r} must contain exactly 32 bytes")
        return cls.from_private_bytes(data)

    @classmethod
    def generate_and_save(cls, path: str | Path) -> KeyPair:
        """Generate a new key pair and persist the private key to disk."""
        kp = cls.generate()
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(kp.private)
        p.chmod(0o600)
        return kp

    @property
    def fingerprint(self) -> str:
        return key_fingerprint(self.public)


def dh(private_bytes: bytes, public_bytes: bytes) -> bytes:
    """Perform X25519 DH: private x public -> 32-byte shared secret."""
    priv = X25519PrivateKey.from_private_bytes(private_bytes)
    pub = X25519PublicKey.from_public_bytes(public_bytes)
    return priv.exchange(pub)


# ─── Noise helpers ─────────────────────────────────────────────────────────────

_NOISE_HASH_LEN = 32  # BLAKE2s output length
_NOISE_PROTOCOL_NAME = b"Noise_IK_25519_ChaChaPoly_BLAKE2s"
_TAG_LEN = 16  # ChaCha20-Poly1305 authentication tag


def _blake2s(data: bytes) -> bytes:
    h = Hash(BLAKE2s(digest_size=_NOISE_HASH_LEN))
    h.update(data)
    return h.finalize()


def _hkdf(chaining_key: bytes, input_material: bytes) -> tuple[bytes, bytes]:
    """Noise HKDF: derive two new 32-byte keys from chaining_key + input."""
    # temp = HMAC-HASH(chaining_key, input_material)
    import hashlib
    import hmac

    temp = hmac.new(chaining_key, input_material, hashlib.blake2s).digest()
    k1 = hmac.new(temp, b"\x01", hashlib.blake2s).digest()
    k2 = hmac.new(temp, k1 + b"\x02", hashlib.blake2s).digest()
    return k1, k2


def _encrypt(key: bytes, nonce: int, ad: bytes, plaintext: bytes) -> bytes:
    """ChaCha20-Poly1305 encrypt with 12-byte nonce (little-endian 64-bit counter)."""
    nonce_bytes = struct.pack("<Q", nonce) + b"\x00" * 4  # 8 + 4 = 12
    cipher = ChaCha20Poly1305(key)
    return cipher.encrypt(nonce_bytes, plaintext, ad)


def _decrypt(key: bytes, nonce: int, ad: bytes, ciphertext: bytes) -> bytes:
    """ChaCha20-Poly1305 decrypt. Raises DecryptionError on authentication failure."""
    nonce_bytes = struct.pack("<Q", nonce) + b"\x00" * 4
    cipher = ChaCha20Poly1305(key)
    try:
        return cipher.decrypt(nonce_bytes, ciphertext, ad)
    except InvalidTag as exc:  # authentication tag mismatch — ciphertext is corrupt or wrong key
        raise DecryptionError(f"AEAD decryption failed: {exc}") from exc


# ─── Noise IK state machine ────────────────────────────────────────────────────


@dataclass
class NoiseSession:
    """Symmetric state after a completed Noise IK handshake.

    Holds the send/receive keys and counters for the data transport phase.
    """

    send_key: bytes  # 32-byte ChaCha20-Poly1305 key for outbound messages
    recv_key: bytes  # 32-byte key for inbound messages
    send_nonce: int = 0
    recv_nonce: int = 0
    handshake_hash: bytes = field(default_factory=bytes)  # For logging

    def encrypt(self, plaintext: bytes) -> bytes:
        """Encrypt a message to the remote party."""
        log.trace("noise.encrypt", nonce=self.send_nonce, plaintext_len=len(plaintext))
        ct = _encrypt(self.send_key, self.send_nonce, b"", plaintext)
        self.send_nonce += 1
        return ct

    def decrypt(self, ciphertext: bytes) -> bytes:
        """Decrypt a message from the remote party."""
        log.trace("noise.decrypt", nonce=self.recv_nonce, ciphertext_len=len(ciphertext))
        pt = _decrypt(self.recv_key, self.recv_nonce, b"", ciphertext)
        self.recv_nonce += 1
        return pt


class HandshakeState:
    """Noise IK handshake state machine.

    Usage (initiator)::

        state = HandshakeState.initiator(local_kp, remote_public)
        msg1 = state.write_message()   # send to responder
        state.read_message(msg2)       # receive from responder
        session = state.finalize()     # ready to use

    Usage (responder)::

        state = HandshakeState.responder(local_kp)
        state.read_message(msg1)       # receive from initiator
        msg2 = state.write_message()   # send back
        session = state.finalize()
    """

    def __init__(
        self,
        is_initiator: bool,
        local_static: KeyPair,
        remote_static_public: bytes | None,
    ) -> None:
        self._is_initiator = is_initiator
        self._local_static = local_static
        self._remote_static_public = remote_static_public

        # Ephemeral key pair (fresh per handshake)
        self._local_ephemeral = KeyPair.generate()
        self._remote_ephemeral_public: bytes | None = None
        self._remote_static_public_received: bytes | None = None

        # Noise symmetric state
        h = _blake2s(_NOISE_PROTOCOL_NAME)
        self._ck: bytes = h  # chaining key
        self._h: bytes = h  # handshake hash
        self._temp_k1: bytes = b""
        self._temp_k2: bytes = b""
        self._temp_k3: bytes = b""

        # Final session keys (set after finalize())
        self._send_key: bytes | None = None
        self._recv_key: bytes | None = None
        self._done = False

        # Mix the prologue (empty for Umbra)
        self._mix_hash(b"")
        # Mix the responder's static public key into h (IK pattern pre-message)
        if is_initiator and remote_static_public:
            self._mix_hash(remote_static_public)
        else:
            self._mix_hash(local_static.public)

    @classmethod
    def initiator(cls, local_static: KeyPair, remote_static_public: bytes) -> HandshakeState:
        return cls(True, local_static, remote_static_public)

    @classmethod
    def responder(cls, local_static: KeyPair) -> HandshakeState:
        return cls(False, local_static, None)

    def _mix_hash(self, data: bytes) -> None:
        self._h = _blake2s(self._h + data)

    def _mix_key(self, input_key_material: bytes) -> None:
        self._ck, temp_k = _hkdf(self._ck, input_key_material)
        self._temp_k = temp_k  # will be used as cipher key

    def write_message(self, payload: bytes = b"") -> bytes:
        """Produce the next handshake message."""
        log.trace("noise.handshake.write", is_initiator=self._is_initiator)
        if self._is_initiator:
            return self._write_initiator_message(payload)
        return self._write_responder_message(payload)

    def read_message(self, data: bytes) -> bytes:
        """Consume the next handshake message. Returns decrypted payload."""
        log.trace("noise.handshake.read", is_initiator=self._is_initiator, data_len=len(data))
        if self._is_initiator:
            return self._read_responder_message(data)
        return self._read_initiator_message(data)

    def _write_initiator_message(self, payload: bytes) -> bytes:
        """-> e, es, s, ss"""
        out = bytearray()

        # e (ephemeral public key, 32 bytes plaintext)
        e_pub = self._local_ephemeral.public
        out += e_pub
        self._mix_hash(e_pub)

        # es = DH(initiator_ephemeral, responder_static)
        assert self._remote_static_public is not None
        shared_es = dh(self._local_ephemeral.private, self._remote_static_public)
        self._mix_key(shared_es)

        # s (static public key, encrypted with current key)
        s_ct = _encrypt(self._temp_k, 0, self._h, self._local_static.public)
        out += s_ct
        self._mix_hash(s_ct)

        # ss = DH(initiator_static, responder_static)
        shared_ss = dh(self._local_static.private, self._remote_static_public)
        self._mix_key(shared_ss)

        # payload
        payload_ct = _encrypt(self._temp_k, 0, self._h, payload)
        out += payload_ct
        self._mix_hash(payload_ct)

        return bytes(out)

    def _read_initiator_message(self, data: bytes) -> bytes:
        """Responder reads: <- e, es, s, ss"""
        offset = 0

        # e
        re_pub = data[offset : offset + 32]
        offset += 32
        self._remote_ephemeral_public = re_pub
        self._mix_hash(re_pub)

        # es = DH(responder_static, initiator_ephemeral)
        shared_es = dh(self._local_static.private, re_pub)
        self._mix_key(shared_es)

        # s (decrypt initiator static key)
        s_ct_len = 32 + _TAG_LEN
        s_ct = data[offset : offset + s_ct_len]
        offset += s_ct_len
        rs_pub = _decrypt(self._temp_k, 0, self._h, s_ct)
        self._remote_static_public_received = rs_pub
        self._mix_hash(s_ct)

        # ss = DH(responder_static, initiator_static)
        shared_ss = dh(self._local_static.private, rs_pub)
        self._mix_key(shared_ss)

        # payload
        payload_ct = data[offset:]
        payload = _decrypt(self._temp_k, 0, self._h, payload_ct)
        self._mix_hash(payload_ct)

        return payload

    def _write_responder_message(self, payload: bytes = b"") -> bytes:
        """<- e, ee, se"""
        out = bytearray()

        # e
        e_pub = self._local_ephemeral.public
        out += e_pub
        self._mix_hash(e_pub)

        # ee = DH(responder_ephemeral, initiator_ephemeral)
        assert self._remote_ephemeral_public is not None
        shared_ee = dh(self._local_ephemeral.private, self._remote_ephemeral_public)
        self._mix_key(shared_ee)

        # se = DH(responder_ephemeral, initiator_static)
        assert self._remote_static_public_received is not None
        shared_se = dh(self._local_ephemeral.private, self._remote_static_public_received)
        self._mix_key(shared_se)

        # payload
        payload_ct = _encrypt(self._temp_k, 0, self._h, payload)
        out += payload_ct
        self._mix_hash(payload_ct)

        return bytes(out)

    def _read_responder_message(self, data: bytes) -> bytes:
        """Initiator reads: <- e, ee, se"""
        offset = 0

        # e
        re_pub = data[offset : offset + 32]
        offset += 32
        self._remote_ephemeral_public = re_pub
        self._mix_hash(re_pub)

        # ee
        shared_ee = dh(self._local_ephemeral.private, re_pub)
        self._mix_key(shared_ee)

        # se = DH(initiator_static, responder_ephemeral)
        shared_se = dh(self._local_static.private, re_pub)
        self._mix_key(shared_se)

        # payload
        payload_ct = data[offset:]
        payload = _decrypt(self._temp_k, 0, self._h, payload_ct)
        self._mix_hash(payload_ct)

        return payload

    def finalize(self) -> NoiseSession:
        """Derive the final send/recv keys. Call once after all messages exchanged."""
        if self._done:
            raise HandshakeError("Handshake already finalized")
        self._done = True

        k1, k2 = _hkdf(self._ck, b"")
        log.trace("noise.handshake.finalized", is_initiator=self._is_initiator)
        if self._is_initiator:
            return NoiseSession(send_key=k1, recv_key=k2, handshake_hash=self._h)
        return NoiseSession(send_key=k2, recv_key=k1, handshake_hash=self._h)
