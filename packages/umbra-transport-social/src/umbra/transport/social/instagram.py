"""Instagram DM transport — tunnels data through Instagram Direct Messages.

Architecture
------------
Uses ``instagrapi`` (an unofficial Instagram async-compatible client) to send
and receive Direct Messages.  Because ``instagrapi`` exposes a synchronous API,
all blocking calls are dispatched to a thread-pool via
``anyio.to_thread.run_sync``, keeping the asyncio event loop free.

Authentication
--------------
On first run, provide ``username`` and ``password``; the client authenticates
and saves a ``session.json`` to ``<session_dir>/``.  Subsequent runs load the
session directly, skipping the password exchange.

Rate limits (very conservative — Instagram enforces strict DM limits):
  - 3 messages per minute
  - Max message size: 2 000 bytes

Thread / Peer IDs
-----------------
``connect(address)`` accepts the numeric **Instagram user ID** of the peer
account (e.g. ``"123456789"``).  Obtain it via the Instagram app (settings →
account → copy user ID) or via:

    python -c "
    from instagrapi import Client
    cl = Client()
    cl.login('user', 'pass')
    print(cl.user_id_from_username('target_username'))
    "

Receive is **poll-based** at ``poll_interval`` seconds (default: 10 s).
The background poller fetches the Direct inbox and enqueues new messages from
the relay account.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path
from typing import Any

import anyio

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("instagram")
_QUEUE_DEPTH = 256


class InstagramTransport(BaseTransport):
    """Instagram DM transport using ``instagrapi``.

    Sends Umbra tunnel frames as Instagram Direct Messages encoded with
    base65536.  Receive is poll-based.

    ``instagrapi`` is an optional dependency — install with:
        uv add 'umbra-transport-social[instagram]'

    Args:
        username:     Instagram username.
        password:     Instagram password (prefer env var
                      ``UMBRA_TRANSPORT_INSTAGRAM_PASSWORD``).
        session_dir:  Directory for persisting the instagrapi session JSON.
        encoding:     Payload encoding (``"base65536"``, ``"base64"`` …).
        rate_limit:   Token-bucket rate string (e.g. ``"3/minute"``).
        poll_interval: Seconds between DM inbox polls.
        max_message_size: Maximum binary payload per DM (bytes).
        recv_timeout: Seconds ``recv()`` waits before raising.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/instagram/",
        encoding: str = "base65536",
        rate_limit: str = "3/minute",
        poll_interval: float = 10.0,
        max_message_size: int = 2_000,
        recv_timeout: float = 300.0,
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._username = username
        self._password = password
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._poll_interval = poll_interval
        self._max_message_size = max_message_size
        self._recv_timeout = recv_timeout

        Path(session_dir).mkdir(parents=True, exist_ok=True)
        self._session_path = Path(session_dir) / "session.json"

        # Runtime state
        self._client: Any = None  # instagrapi.Client (sync)
        self._peer_id: str = ""
        self._thread_id: str | None = None
        self._last_item_id: str | None = None

        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._poll_task: asyncio.Task[None] | None = None

    # ───────────────────────────────────────── Transport protocol ─────────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Open the Instagram DM transport to a peer account.

        Args:
            address: Numeric Instagram user ID of the peer/relay account
                     (e.g. ``"123456789"``).
        """
        try:
            from instagrapi import Client as InstaClient  # type: ignore[import-untyped]
        except ImportError as exc:
            raise TransportError(
                "instagrapi is required for the Instagram transport. "
                "Install it with: uv add 'umbra-transport-social[instagram]'"
            ) from exc

        self._peer_id = address
        log.info("instagram.connecting", peer=address)

        self._client = InstaClient()

        # Authenticate
        if self._session_path.exists():
            log.debug("instagram.loading_session", path=str(self._session_path))
            await anyio.to_thread.run_sync(self._sync_load_session)
        else:
            if not self._username or not self._password:
                raise TransportError(
                    "Instagram transport requires username + password for first-time login. "
                    "Set them in [transport.instagram] or via env vars."
                )
            log.info("instagram.logging_in", username=self._username)
            await anyio.to_thread.run_sync(self._sync_login)
            log.info("instagram.login_ok", username=self._username)

        # Resolve the 1-to-1 thread with the peer
        self._thread_id = await anyio.to_thread.run_sync(
            lambda: self._sync_get_or_create_thread(address)
        )
        log.debug("instagram.thread_resolved", thread_id=self._thread_id)

        # Seed cursor to avoid replaying old messages
        await anyio.to_thread.run_sync(self._sync_seed_cursor)

        # Start background poll loop
        self._poll_task = asyncio.create_task(self._poll_loop())

        self._on_connected()
        log.info("instagram.connected", peer=address)

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        if len(data) > self._max_message_size:
            raise TransportError(
                f"Payload {len(data)} B exceeds max_message_size {self._max_message_size} B"
            )
        await self._rate_limiter.acquire()
        encoded = self._encoder.encode(data)
        text = encoded.decode("utf-8") if isinstance(encoded, bytes) else encoded
        try:
            await anyio.to_thread.run_sync(lambda: self._sync_send_dm(text))
        except Exception as exc:
            self._record_error()
            raise TransportError(f"Instagram send_dm failed: {exc}") from exc
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=self._recv_timeout)
        except TimeoutError:
            raise TransportDisconnectedError(
                f"{self._transport_id}: recv timed out after {self._recv_timeout}s"
            ) from None
        return data[:max_bytes]

    async def close(self) -> None:
        if self._poll_task is not None:
            self._poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poll_task
            self._poll_task = None
        if self._client is not None:
            with contextlib.suppress(Exception):
                await anyio.to_thread.run_sync(self._client.logout)
            self._client = None
        await super().close()
        log.info("instagram.closed")

    # ───────────────────────────────────────── Sync helpers (thread pool) ─────

    def _sync_login(self) -> None:
        """Login and save session — runs in a thread pool."""
        assert self._client is not None
        try:
            self._client.login(self._username, self._password)
        except Exception as exc:
            raise TransportError(f"Instagram login failed: {exc}") from exc
        self._sync_save_session()

    def _sync_load_session(self) -> None:
        """Load a saved instagrapi session — runs in a thread pool."""
        assert self._client is not None
        try:
            session_data = json.loads(self._session_path.read_text(encoding="utf-8"))
            self._client.set_settings(session_data)
            self._client.get_timeline_feed()  # validate session is still alive
        except Exception:
            # Session expired or invalid — fall back to password login
            log.warning("instagram.session_expired_relogin")
            self._sync_login()

    def _sync_save_session(self) -> None:
        """Persist the current instagrapi session — runs in a thread pool."""
        assert self._client is not None
        settings = self._client.get_settings()
        self._session_path.write_text(
            json.dumps(settings, indent=2, default=str), encoding="utf-8"
        )
        log.debug("instagram.session_saved", path=str(self._session_path))

    def _sync_get_or_create_thread(self, peer_id: str) -> str:
        """Return the DM thread ID for a 1-to-1 conversation — runs in thread pool."""
        assert self._client is not None
        try:
            thread = self._client.direct_thread_by_participants([int(peer_id)])
            return str(thread.id)
        except Exception:
            # Thread doesn't exist yet; it will be created on first send
            return ""

    def _sync_send_dm(self, text: str) -> None:
        """Send a DM to the peer — runs in a thread pool."""
        assert self._client is not None
        self._client.direct_send(text, user_ids=[int(self._peer_id)])

    def _sync_seed_cursor(self) -> None:
        """Seed the last_item_id cursor to avoid replaying old messages."""
        assert self._client is not None
        try:
            if self._thread_id:
                thread = self._client.direct_thread(self._thread_id)
                items = thread.messages if thread else []
            else:
                items = []
            if items:
                self._last_item_id = str(items[0].id)
                log.debug("instagram.cursor_seeded", last_id=self._last_item_id)
        except Exception as exc:
            log.debug("instagram.cursor_seed_error", error=str(exc))

    def _sync_fetch_new_messages(self) -> list[str]:
        """Poll DM thread and return new message texts — runs in thread pool."""
        assert self._client is not None
        if not self._thread_id:
            return []
        try:
            thread = self._client.direct_thread(self._thread_id)
        except Exception:
            return []

        items = thread.messages if thread else []
        if not items:
            return []

        new_texts: list[str] = []
        new_last_id = self._last_item_id
        my_id = str(self._client.user_id) if hasattr(self._client, "user_id") else ""

        # Items are newest-first; reverse to deliver in chronological order
        for item in reversed(items):
            item_id = str(item.id)
            if self._last_item_id is not None:
                try:
                    if int(item_id) <= int(self._last_item_id):
                        continue
                except ValueError:
                    # Non-numeric IDs: log and skip to avoid infinite replay
                    log.debug(
                        "instagram.non_numeric_item_id",
                        item_id=item_id,
                        last_id=self._last_item_id,
                    )
                    continue

            # Skip messages we sent ourselves
            sender = str(getattr(item, "user_id", "") or "")
            if sender and sender == my_id:
                new_last_id = item_id
                continue

            text = getattr(item, "text", None) or ""
            if text:
                new_texts.append(text)
            new_last_id = item_id

        if new_last_id and new_last_id != self._last_item_id:
            self._last_item_id = new_last_id

        return new_texts

    # ───────────────────────────────────────── Background polling ─────────────

    async def _poll_loop(self) -> None:
        """Background task: poll DM thread, decode new messages, enqueue them."""
        consecutive_errors = 0
        while self.is_connected:
            try:
                new_texts = await anyio.to_thread.run_sync(self._sync_fetch_new_messages)
                for text in new_texts:
                    self._enqueue(text)
                consecutive_errors = 0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                consecutive_errors += 1
                self._record_error()
                backoff = min(10.0 * consecutive_errors, 120.0)
                log.warning(
                    "instagram.poll_error",
                    error=str(exc),
                    consecutive=consecutive_errors,
                    backoff=backoff,
                )
                await anyio.sleep(backoff)
                continue

            await anyio.sleep(self._poll_interval)

    def _enqueue(self, text: str) -> None:
        """Decode an encoded DM text and push raw bytes to the recv queue."""
        try:
            decoded = self._encoder.decode(text.encode("utf-8"))
            if not self._recv_queue.full():
                self._recv_queue.put_nowait(decoded)
            else:
                log.warning("instagram.recv_queue_full")
        except Exception as exc:
            log.debug("instagram.decode_error", error=str(exc))


__all__ = ["InstagramTransport"]
