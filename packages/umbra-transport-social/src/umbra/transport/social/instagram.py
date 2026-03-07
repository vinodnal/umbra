"""Instagram transport.

Routes tunnel data through Instagram Direct Messages.

Architecture
------------
Uses **instagrapi** (https://pypi.org/project/instagrapi/) — a pure-Python
reverse-engineered Instagram Private API client.  Because instagrapi is
synchronous, all blocking calls are executed in a thread pool via
``anyio.to_thread.run_sync``.

    Credentials → instagrapi Client.login() → session JSON persisted
    send()  → thread pool: Client.direct_send(text, [peer_user_id])
    recv()  ← background poll task (anyio.sleep + thread pool poll)
               asyncio.Queue[bytes]

Rate limits
-----------
3 messages / minute — Instagram DM limits are tight; exceeding them risks
temporary action blocks.  The token-bucket rate limiter enforces this.

Two Instagram accounts are required
-------------------------------------
- **Client account** — authenticates, sends DMs to the relay
- **Server/relay account** — same transport on the other side, polls for DMs

``connect(address)`` — *address* is the numeric Instagram user ID (string)
of the peer account.  Obtain with::

    from instagrapi import Client
    cl = Client(); cl.login("user", "pass"); print(cl.user_id_from_username("relay"))

Optional dependency
-------------------
``instagrapi`` is an optional extra::

    uv add instagrapi --package umbra-transport-social

If not installed, ``_platform_setup`` raises ``TransportError`` with
installation instructions.
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import Any

import anyio

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.transport.social.base import SocialTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("instagram")
_QUEUE_DEPTH = 256


class InstagramTransport(SocialTransport):
    """Instagram DM transport using the instagrapi private-API client.

    All blocking instagrapi calls run in a thread pool via
    ``anyio.to_thread.run_sync`` so they do not block the asyncio event loop.

    See module docstring for full architecture and constraints.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/instagram/",
        encoding: str = "base65536",
        rate_limit: str = "3/minute",
        max_message_size: int = 20_000,
        recv_timeout: float = 300.0,
        poll_interval: float = 10.0,
    ) -> None:
        super().__init__(
            _TRANSPORT_ID,
            session_dir=session_dir,
            encoding=encoding,
            rate_limit=rate_limit,
            max_message_size=max_message_size,
            recv_timeout=recv_timeout,
        )
        self._username = username
        self._password = password
        self._poll_interval = poll_interval

        Path(session_dir).mkdir(parents=True, exist_ok=True)
        self._session_path = Path(session_dir) / "session.json"

        # Runtime state — set in _platform_setup
        self._client: Any = None  # instagrapi.Client
        self._peer_id: str = ""
        self._thread_id: str | None = None
        self._last_message_id: str | None = None
        self._poll_task: asyncio.Task[None] | None = None

    # ── SocialTransport hooks ─────────────────────────────────────────────────

    async def _platform_setup(self, address: str, **kwargs: Any) -> None:  # noqa: ANN401
        """Authenticate with Instagram and start background polling.

        Args:
            address: Numeric Instagram user ID of the peer/relay account.
        """
        try:
            from instagrapi import Client as InstaClient  # type: ignore[import-untyped]
        except ImportError as exc:
            raise TransportError(
                "instagrapi is required for the Instagram transport. "
                "Install it with: uv add instagrapi --package umbra-transport-social"
            ) from exc

        self._peer_id = address
        self._client = InstaClient()
        log.info("instagram.connecting", peer=address)

        # Authenticate (blocking — run in thread pool)
        await anyio.to_thread.run_sync(self._sync_authenticate, InstaClient)

        # Resolve DM thread ID for this peer
        await anyio.to_thread.run_sync(self._sync_resolve_thread)

        # Seed cursor
        await anyio.to_thread.run_sync(self._sync_seed_cursor)

        # Start background poller
        self._poll_task = asyncio.create_task(self._poll_loop())
        log.info("instagram.connected", peer=address)

    async def _platform_send(self, encoded: str) -> None:
        """Send *encoded* text to the Instagram DM thread."""
        await anyio.to_thread.run_sync(self._sync_send, encoded)

    async def _platform_close(self) -> None:
        """Cancel poll task and log out from Instagram."""
        if self._poll_task is not None:
            self._poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poll_task
            self._poll_task = None
        if self._client is not None:
            with contextlib.suppress(Exception):
                await anyio.to_thread.run_sync(self._client.logout)
            self._client = None
        log.info("instagram.closed")

    # ── Synchronous helpers (run in thread pool) ──────────────────────────────

    def _sync_authenticate(self, InstaClient: type) -> None:
        """Load cached session or perform fresh login."""
        if self._session_path.exists():
            try:
                self._client.load_settings(str(self._session_path))
                self._client.login(self._username, self._password)
                log.debug("instagram.session_loaded", path=str(self._session_path))
                return
            except Exception as exc:
                log.warning("instagram.session_reload_failed", error=str(exc))
                # Fall through to fresh login

        if not self._username or not self._password:
            raise TransportError(
                "Instagram transport requires username + password. "
                "Set them in [transport.instagram] or via env vars."
            )
        try:
            self._client.login(self._username, self._password)
        except Exception as exc:
            raise TransportError(f"Instagram login failed: {exc}") from exc

        self._session_path.parent.mkdir(parents=True, exist_ok=True)
        self._client.dump_settings(str(self._session_path))
        log.info("instagram.login_ok", username=self._username)

    def _sync_resolve_thread(self) -> None:
        """Look up (or create) the DM thread with *peer_id*."""
        try:
            threads = self._client.direct_threads(amount=20)
            for thread in threads:
                user_ids = [str(u.pk) for u in thread.users]
                if self._peer_id in user_ids:
                    self._thread_id = str(thread.id)
                    log.debug("instagram.thread_found", thread_id=self._thread_id)
                    return
        except Exception as exc:
            log.debug("instagram.thread_resolve_error", error=str(exc))
        # No existing thread — it will be created on first send
        log.debug("instagram.no_existing_thread", peer=self._peer_id)

    def _sync_seed_cursor(self) -> None:
        """Set cursor to latest message so we don't replay history."""
        if self._thread_id is None:
            return
        try:
            thread = self._client.direct_thread(self._thread_id, amount=1)
            if thread.messages:
                self._last_message_id = str(thread.messages[0].id)
                log.debug("instagram.cursor_seeded", last_id=self._last_message_id)
        except Exception as exc:
            log.debug("instagram.cursor_seed_error", error=str(exc))

    def _sync_send(self, encoded: str) -> None:
        """Send an encoded message to the peer via instagrapi."""
        try:
            if self._thread_id:
                self._client.direct_send(encoded, thread_ids=[self._thread_id])
            else:
                # First send — creates the thread
                result = self._client.direct_send(encoded, user_ids=[int(self._peer_id)])
                # Capture the thread ID from the response
                thread_id = getattr(result, "id", None)
                if thread_id is not None:
                    self._thread_id = str(thread_id)
        except Exception as exc:
            self._record_error()
            raise TransportError(f"Instagram send failed: {exc}") from exc
        self._record_sent(len(encoded.encode()))

    def _sync_poll(self) -> list[Any]:
        """Fetch new messages from the DM thread (blocking)."""
        if self._thread_id is None:
            return []
        try:
            thread = self._client.direct_thread(self._thread_id, amount=20)
            msgs = list(thread.messages) if thread.messages else []
            # Thread returns newest-first; reverse for chronological order
            return list(reversed(msgs))
        except Exception as exc:
            raise RuntimeError(f"Instagram poll failed: {exc}") from exc

    # ── Background polling ────────────────────────────────────────────────────

    async def _poll_loop(self) -> None:
        """Background task: poll DM thread and enqueue new peer messages."""
        own_pk = ""
        with contextlib.suppress(Exception):
            own_pk = str(self._client.user_id)

        consecutive_errors = 0
        while self._connected:
            try:
                messages = await anyio.to_thread.run_sync(self._sync_poll)
                new = _filter_new(messages, self._last_message_id, own_pk)
                for msg in new:
                    text = getattr(msg, "text", None) or ""
                    if text:
                        self._enqueue(text)
                    self._last_message_id = str(msg.id)
                consecutive_errors = 0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                consecutive_errors += 1
                self._record_error()
                backoff = min(30.0 * consecutive_errors, 300.0)
                log.warning(
                    "instagram.poll_error",
                    error=str(exc),
                    consecutive=consecutive_errors,
                    backoff=backoff,
                )
                with contextlib.suppress(asyncio.CancelledError):
                    await anyio.sleep(backoff)
                continue

            with contextlib.suppress(asyncio.CancelledError):
                await anyio.sleep(self._poll_interval)

    # ── recv override ─────────────────────────────────────────────────────────

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Block until a DM arrives from the peer."""
        if not self._connected:
            raise TransportDisconnectedError(str(self._transport_id))
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=self._recv_timeout)
        except TimeoutError:
            raise TransportDisconnectedError(
                f"{self._transport_id}: recv timed out after {self._recv_timeout}s"
            ) from None
        return data[:max_bytes]


# ── Helper ────────────────────────────────────────────────────────────────────


def _filter_new(messages: list[Any], last_seen_id: str | None, own_pk: str) -> list[Any]:
    """Return messages newer than *last_seen_id* not sent by *own_pk*.

    Instagram message IDs are numeric snowflakes; comparison is numeric.
    If either ID is non-numeric the message is included (safe default).
    """
    result: list[Any] = []
    for msg in messages:
        msg_id = str(msg.id)
        # Skip already-seen (IDs are numeric and monotonically increasing)
        if last_seen_id is not None:
            try:
                if int(msg_id) <= int(last_seen_id):
                    continue
            except ValueError:
                log.debug(
                    "instagram.non_numeric_message_id",
                    msg_id=msg_id,
                    last_seen_id=last_seen_id,
                )
        # Skip messages we sent ourselves
        sender = str(getattr(msg, "user_id", None) or "")
        if own_pk and sender == own_pk:
            continue
        result.append(msg)
    return result


__all__ = ["InstagramTransport"]
