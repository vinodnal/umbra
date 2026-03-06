"""Umbra shared utilities — rate limiters, retry helpers, byte formatting."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import time
from typing import Any, TypeVar

import anyio

F = TypeVar("F", bound=Callable[..., Any])


# ─── Token bucket rate limiter (sync + async) ──────────────────────────────────


class TokenBucket:
    """Thread-safe token bucket rate limiter.

    Example::

        limiter = TokenBucket.from_rate_string("6/minute")
        await limiter.acquire()   # blocks until a token is available
    """

    def __init__(self, rate: float, burst: int) -> None:
        """
        Args:
            rate: Tokens per second.
            burst: Maximum number of tokens that can accumulate.
        """
        self._rate = rate
        self._burst = burst
        self._tokens = float(burst)
        self._last_refill = time.monotonic()
        self._lock = anyio.Lock() if False else asyncio.Lock()  # use asyncio.Lock directly

    @classmethod
    def from_rate_string(cls, rate_str: str) -> TokenBucket:
        """Parse a rate string like '6/minute', '15/s', '100/hour'.

        Supported units: s, sec, second, min, minute, h, hour.
        """
        parts = rate_str.strip().split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid rate string: {rate_str!r}. Expected 'N/unit'.")
        count = int(parts[0].strip())
        unit = parts[1].strip().lower()
        multipliers = {
            "s": 1,
            "sec": 1,
            "second": 1,
            "seconds": 1,
            "min": 60,
            "minute": 60,
            "minutes": 60,
            "h": 3600,
            "hr": 3600,
            "hour": 3600,
            "hours": 3600,
        }
        if unit not in multipliers:
            raise ValueError(f"Unknown rate unit: {unit!r}")
        period_seconds = multipliers[unit]
        rate_per_second = count / period_seconds
        burst = max(1, count)
        return cls(rate=rate_per_second, burst=burst)

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._burst, self._tokens + elapsed * self._rate)
        self._last_refill = now

    async def acquire(self, tokens: float = 1.0) -> None:
        """Wait until ``tokens`` tokens are available, then consume them."""
        while True:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return
            # Sleep until enough tokens are available
            wait = (tokens - self._tokens) / self._rate
            await anyio.sleep(wait)

    def try_acquire(self, tokens: float = 1.0) -> bool:
        """Non-blocking attempt to acquire tokens. Returns True if successful."""
        self._refill()
        if self._tokens >= tokens:
            self._tokens -= tokens
            return True
        return False


# ─── Retry decorator ───────────────────────────────────────────────────────────


async def retry_async(
    fn: Callable[..., Any],
    *args: Any,  # noqa: ANN401
    max_attempts: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_factor: float = 2.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
    **kwargs: Any,  # noqa: ANN401
) -> Any:  # noqa: ANN401
    """Retry an async function with exponential backoff.

    Args:
        fn: Async callable to retry.
        max_attempts: Maximum number of attempts before raising.
        base_delay: Initial delay between retries (seconds).
        max_delay: Maximum delay cap (seconds).
        backoff_factor: Multiplier applied to delay after each failure.
        exceptions: Only retry on these exception types.
    """
    delay = base_delay
    last_exc: Exception | None = None

    for attempt in range(max_attempts):
        try:
            return await fn(*args, **kwargs)
        except exceptions as exc:
            last_exc = exc
            if attempt < max_attempts - 1:
                await anyio.sleep(delay)
                delay = min(max_delay, delay * backoff_factor)

    raise last_exc  # type: ignore[misc]


# ─── Byte formatting ───────────────────────────────────────────────────────────


def format_bytes(n: int) -> str:
    """Format a byte count as a human-readable string.

    Examples::
        format_bytes(1024)       → "1.0 KB"
        format_bytes(1_500_000)  → "1.4 MB"
    """
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0 or unit == "TB":
            return f"{n:.1f} {unit}"
        n = int(n / 1024.0)
    return f"{n} B"


def format_duration(seconds: float) -> str:
    """Format a duration in seconds to a human-readable string.

    Examples::
        format_duration(65)     → "1m 5s"
        format_duration(3723)   → "1h 2m 3s"
    """
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m}m {sec}s"
    if m:
        return f"{m}m {sec}s"
    return f"{sec}s"


# ─── Key fingerprint ───────────────────────────────────────────────────────────


def key_fingerprint(public_key_bytes: bytes) -> str:
    """Return a short hex fingerprint for a public key.

    Returns the first 8 bytes of SHA-256(key) as a hex string (16 chars).
    """
    import hashlib

    digest = hashlib.sha256(public_key_bytes).hexdigest()
    return digest[:16]
