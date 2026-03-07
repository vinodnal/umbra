"""Server access control — key allowlist and per-client rate limiting.

The ``AccessControl`` class decides whether incoming tunnel connections
should be admitted based on:

1. **Key allowlist**: Only Noise IK public keys listed in an *allowed keys*
   directory are permitted.  Adding a ``<fingerprint>.pub`` file to the
   directory dynamically grants access without a server restart.

2. **Per-client rate limiting**: Each public key gets a token bucket that
   limits how many new sessions it can open per second, preventing DoS
   amplification.

3. **Session cap**: A global maximum number of concurrent sessions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import time
from typing import Any

from umbra.common.errors import AuthError
from umbra.common.logging import get_logger
from umbra.common.utils import TokenBucket

log = get_logger(__name__)

_DEFAULT_RATE_LIMIT = "5/minute"  # new sessions per client per minute
_FINGERPRINT_LEN = 16  # bytes shown in hex (32 hex chars)


def _fingerprint(public_key: bytes) -> str:
    """Return a short hex fingerprint for a 32-byte Noise public key."""
    return hashlib.blake2b(public_key, digest_size=_FINGERPRINT_LEN).hexdigest()


@dataclass
class _ClientState:
    public_key: bytes
    fingerprint: str
    bucket: TokenBucket
    session_count: int = 0
    total_sessions: int = 0
    last_seen: float = field(default_factory=time.monotonic)


class AccessControl:
    """Access controller for the Umbra server.

    Args:
        allowed_keys_dir: Directory containing ``*.pub`` files (raw 32-byte
                          Noise public keys).  Pass ``None`` to allow all.
        max_sessions:     Global session cap (0 = unlimited).
        rate_limit:       Per-client new-session rate as ``"<n>/second|minute|hour"``.

    Usage::

        ac = AccessControl(allowed_keys_dir="keys/allowed/", max_sessions=100)
        ac.admit(client_public_key)      # raises AuthError if denied
        ac.on_session_opened(key)        # increment count
        ac.on_session_closed(key)        # decrement count
    """

    def __init__(
        self,
        allowed_keys_dir: str | Path | None = None,
        max_sessions: int = 100,
        rate_limit: str = _DEFAULT_RATE_LIMIT,
    ) -> None:
        self._keys_dir: Path | None = None
        if allowed_keys_dir is not None:
            self._keys_dir = Path(allowed_keys_dir)
            self._keys_dir.mkdir(parents=True, exist_ok=True)

        self._max_sessions = max_sessions
        self._rate_limit_str = rate_limit
        self._clients: dict[str, _ClientState] = {}
        self._total_sessions: int = 0

    # ──────────────────────────────────────── public API ──────────────────────

    def admit(self, public_key: bytes) -> None:
        """Decide whether to admit a connection from *public_key*.

        Raises:
            AuthError: If access is denied (unknown key, rate limit, or cap).
        """
        fp = _fingerprint(public_key)
        log.trace(
            "access.admit_start",
            fingerprint=fp[:16],
            total_sessions=self._total_sessions,
            max_sessions=self._max_sessions,
            keys_dir_set=self._keys_dir is not None,
        )

        # 1. Key allowlist check
        if self._keys_dir is not None and not self._is_allowed(public_key, fp):
            raise AuthError(
                f"Unknown client key (fingerprint {fp[:16]}…). "
                f"Add {fp}.pub to {self._keys_dir} to allow access."
            )

        # 2. Global session cap
        if self._max_sessions > 0 and self._total_sessions >= self._max_sessions:
            raise AuthError(f"Session cap reached ({self._max_sessions} max). Try again later.")

        # 3. Per-client rate limit
        state = self._get_or_create(public_key, fp)
        if not state.bucket.try_acquire():
            raise AuthError(f"Client {fp[:16]}… is creating sessions too fast. Try again later.")

        log.trace("access.admit_ok", fingerprint=fp[:16])
        log.info("access.admitted", fingerprint=fp[:16])

    def on_session_opened(self, public_key: bytes) -> None:
        """Call after a session has been successfully opened."""
        fp = _fingerprint(public_key)
        state = self._get_or_create(public_key, fp)
        state.session_count += 1
        state.total_sessions += 1
        state.last_seen = time.monotonic()
        self._total_sessions += 1
        log.debug(
            "access.session_opened",
            fingerprint=fp[:16],
            client_sessions=state.session_count,
            total_sessions=self._total_sessions,
        )

    def on_session_closed(self, public_key: bytes) -> None:
        """Call when a session is closed."""
        fp = _fingerprint(public_key)
        if fp in self._clients:
            self._clients[fp].session_count = max(0, self._clients[fp].session_count - 1)
        self._total_sessions = max(0, self._total_sessions - 1)
        log.debug(
            "access.session_closed",
            fingerprint=fp[:16],
            total_sessions=self._total_sessions,
        )

    def add_key(self, public_key: bytes) -> None:
        """Dynamically allow *public_key* (writes to allowed_keys_dir if set)."""
        fp = _fingerprint(public_key)
        if self._keys_dir is not None:
            (self._keys_dir / f"{fp}.pub").write_bytes(public_key)
            log.info("access.key_added", fingerprint=fp[:16])

    def remove_key(self, public_key: bytes) -> None:
        """Revoke *public_key* (removes from allowed_keys_dir if set)."""
        fp = _fingerprint(public_key)
        if self._keys_dir is not None:
            path = self._keys_dir / f"{fp}.pub"
            if path.exists():
                path.unlink()
                log.info("access.key_removed", fingerprint=fp[:16])

    def stats(self) -> list[dict[str, Any]]:
        """Return per-client statistics."""
        return [
            {
                "fingerprint": s.fingerprint[:16],
                "session_count": s.session_count,
                "total_sessions": s.total_sessions,
                "last_seen": s.last_seen,
            }
            for s in self._clients.values()
        ]

    @property
    def total_sessions(self) -> int:
        return self._total_sessions

    # ─────────────────────────────────────── internals ────────────────────────

    def _is_allowed(self, public_key: bytes, fp: str) -> bool:
        """Check the keys directory for a matching .pub file."""
        assert self._keys_dir is not None
        log.trace("access.key_check", fingerprint=fp[:16], keys_dir=str(self._keys_dir))
        # Exact fingerprint match
        if (self._keys_dir / f"{fp}.pub").exists():
            stored = (self._keys_dir / f"{fp}.pub").read_bytes()
            match = stored == public_key
            log.trace("access.key_exact_match", fingerprint=fp[:16], matched=match)
            return match
        # Scan all .pub files (handles custom naming)
        for f in self._keys_dir.glob("*.pub"):
            try:
                if f.read_bytes() == public_key:
                    log.trace("access.key_scan_match", fingerprint=fp[:16], file=f.name)
                    return True
            except OSError:
                continue
        log.trace("access.key_not_found", fingerprint=fp[:16])
        return False

    def _get_or_create(self, public_key: bytes, fp: str) -> _ClientState:
        if fp not in self._clients:
            log.trace("access.new_client_state", fingerprint=fp[:16])
            self._clients[fp] = _ClientState(
                public_key=public_key,
                fingerprint=fp,
                bucket=TokenBucket.from_rate_string(self._rate_limit_str),
            )
        return self._clients[fp]
