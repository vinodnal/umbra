"""Twitter/X DM transport.

Tunnels binary data through Twitter/X Direct Messages using *twikit*, an
unofficial pure-HTTP async client that requires no official API keys.

Architecture
------------
Data flows entirely in Python via ``twikit``'s async ``httpx`` client —
no Node.js subprocess or browser automation required::

    Client               Twitter/X internal HTTPS API            Server
    ──────               ─────────────────────────────           ──────
    encode(data)  ──→    POST /i/api/1.1/dm/new2.json   ──→    poll DM history
    base65536            (≤ 10 000 Unicode chars / DM)         decode(text)
                         rate: ~187 sends / 15 min
                         GET  conversation/{id}.json    ←──    encode + send_dm
                         poll: ≤ 900 req / 15 min
                         (safe at 2 s interval)

Key constraints
---------------
- DM character limit: **10 000 Unicode chars**
- base65536 density: ~2 bits/char → **~2 440 bytes binary per DM**
- Default ``max_message_size``: 2 400 bytes (400-char safety margin)
- Receive is **poll-based** (no DM push API exists on X)
- Conversation ID for 1-to-1 DMs: ``"<min_user_id>-<max_user_id>"``

Two Twitter/X accounts are required
------------------------------------
- **Client account** — authenticates via ``connect()``, sends DMs to the relay
- **Server/relay account** — same transport on the other side, polls for DMs

``connect(address)`` — ``address`` must be the **numeric user ID** (string) of
the peer account (e.g. ``"123456789"``).

Cookie management
-----------------
After the first interactive login a ``cookies.json`` file is persisted in
``session_dir``.  Subsequent invocations load cookies directly, skipping the
password exchange entirely.
"""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import Any

import anyio

from umbra.common.config import TwitterConfig
from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport
from umbra.transport.social.session_store import SessionStore

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("twitter")
_QUEUE_DEPTH = 256


class TwitterTransport(BaseTransport):
    """Twitter/X DM transport — tunnels data through Direct Messages.

    See module docstring for full architecture and constraints.
    """

    config_model = TwitterConfig

    def __init__(
        self,
        username: str = "",
        email: str = "",
        password: str = "",
        session_dir: str = "state/twitter/",
        encoding: str = "base65536",
        rate_limit: str = "12/minute",
        poll_interval: float = 2.0,
        max_message_size: int = 2400,
        recv_timeout: float = 300.0,
    ) -> None:
        super().__init__(_TRANSPORT_ID)

        self._username = username
        self._email = email
        self._password = password
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._poll_interval = poll_interval
        self._max_message_size = max_message_size
        self._recv_timeout = recv_timeout

        # Session persistence (cookies.json lives here)
        Path(session_dir).mkdir(parents=True, exist_ok=True)
        self._session_store = SessionStore(session_dir, platform="twitter")
        self._cookies_path = Path(session_dir) / "cookies.json"

        # Runtime state — populated in connect()
        self._client: Any = None
        self._peer_id: str = ""
        self._my_id: str = ""
        self._conversation_id: str = ""
        self._last_message_id: str | None = None

        # Receive infrastructure
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._poll_task: asyncio.Task[None] | None = None

    # ──────────────────────────────────────────── Transport protocol ──────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Open the Twitter/X transport to a peer account.

        Args:
            address: Numeric Twitter/X user ID of the peer/relay account
                     (e.g. ``"123456789"``).  Obtain via the Twitter web client
                     or ``twkit``'s ``get_user_by_screen_name(name).id``.
        """
        try:
            from twikit import Client as TwikitClient  # type: ignore[import-untyped]
        except ImportError as exc:
            raise TransportError(
                "twikit is required for the Twitter transport. "
                "Install it with: uv add twikit --package umbra-transport-social"
            ) from exc

        self._peer_id = address
        log.info("twitter.connecting", peer=address)

        self._client = TwikitClient("en-US")

        # ── Authenticate ──────────────────────────────────────────────────────
        if self._cookies_path.exists():
            log.debug("twitter.loading_cookies", path=str(self._cookies_path))
            self._client.load_cookies(str(self._cookies_path))
        else:
            if not self._username or not self._password:
                raise TransportError(
                    "Twitter transport requires username + password for first-time login. "
                    "Set them in [transport.twitter] or via env vars."
                )
            log.info("twitter.logging_in", username=self._username)
            try:
                await self._client.login(
                    auth_info_1=self._username,
                    auth_info_2=self._email or self._username,
                    password=self._password,
                )
            except (OSError, RuntimeError) as exc:  # twikit HTTP/network error during login
                raise TransportError(f"Twitter login failed: {exc}") from exc
            self._cookies_path.parent.mkdir(parents=True, exist_ok=True)
            self._client.save_cookies(str(self._cookies_path))
            log.info("twitter.login_ok", username=self._username)

        # ── Discover own user ID ──────────────────────────────────────────────
        try:
            me = await self._client.user_id()
            self._my_id = str(me)
        except (OSError, RuntimeError) as exc:  # twikit HTTP/network error retrieving user ID
            raise TransportError(f"Failed to retrieve own Twitter user ID: {exc}") from exc

        # ── Build deterministic 1-to-1 conversation ID ───────────────────────
        lo, hi = sorted([int(self._my_id), int(self._peer_id)])
        self._conversation_id = f"{lo}-{hi}"
        log.debug("twitter.conversation_id", conv_id=self._conversation_id)

        # ── Seed cursor to avoid replaying old messages ───────────────────────
        await self._seed_cursor()

        # ── Start background poll loop ─────────────────────────────────────────
        self._poll_task = asyncio.create_task(self._poll_loop())

        self._on_connected()
        log.info("twitter.connected", peer=address, my_id=self._my_id)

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
            await self._client.send_dm(user_id=self._peer_id, text=text)
        except (OSError, RuntimeError) as exc:  # twikit HTTP/network error sending DM
            self._record_error()
            raise TransportError(f"Twitter send_dm failed: {exc}") from exc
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
        await super().close()
        log.info("twitter.closed")

    # ──────────────────────────────────────────────── Background polling ──────

    async def _seed_cursor(self) -> None:
        """Fetch the current latest message ID so we don't replay old messages."""
        try:
            messages = await self._client._get_dm_history(self._conversation_id, max_id=None)
            msg_list = list(messages) if messages else []
            if msg_list:
                # Twitter returns newest-first; take first item's ID as cursor
                self._last_message_id = str(msg_list[0].id)
                log.debug("twitter.cursor_seeded", last_id=self._last_message_id)
        except (OSError, RuntimeError, ValueError) as exc:  # twikit HTTP/network error — non-fatal
            log.debug("twitter.cursor_seed_error", error=str(exc))

    async def _poll_loop(self) -> None:
        """Background task: poll DM history, decode new messages, enqueue them."""
        consecutive_errors = 0
        while self.is_connected:
            try:
                messages = await self._client._get_dm_history(self._conversation_id, max_id=None)
                new_msgs = self._filter_new(list(messages) if messages else [])
                for msg in new_msgs:
                    self._enqueue(msg.text)
                    self._last_message_id = str(msg.id)
                consecutive_errors = 0
            except asyncio.CancelledError:
                break
            except (OSError, RuntimeError, ValueError) as exc:  # twikit HTTP/network or parse error
                consecutive_errors += 1
                self._record_error()
                backoff = min(10.0 * consecutive_errors, 120.0)
                log.warning(
                    "twitter.poll_error",
                    error=str(exc),
                    consecutive=consecutive_errors,
                    backoff=backoff,
                )
                await anyio.sleep(backoff)
                continue

            await anyio.sleep(self._poll_interval)

    def _filter_new(self, messages: list[Any]) -> list[Any]:
        """Return peer messages newer than the cursor, in oldest-first order.

        Twitter returns messages newest-first; we reverse to deliver in-order.
        We skip:
        - Messages with ID ≤ ``_last_message_id`` (already seen)
        - Messages sent by ourselves (our own sends appear in history too)
        """
        if not messages:
            return []

        # Reverse to oldest-first for correct delivery order
        ordered = list(reversed(messages))

        result: list[Any] = []
        for msg in ordered:
            msg_id = str(msg.id)

            # Skip already-seen by cursor (snowflake IDs are monotonically increasing)
            if self._last_message_id is not None:
                try:
                    if int(msg_id) <= int(self._last_message_id):
                        continue
                except ValueError:
                    continue

            # Skip messages we sent ourselves
            sender = str(getattr(msg, "sender_id", None) or getattr(msg, "author_id", None) or "")
            if sender and sender == self._my_id:
                continue

            result.append(msg)

        return result

    def _enqueue(self, text: str) -> None:
        """Decode a base65536-encoded DM text and push raw bytes to recv queue."""
        try:
            decoded = self._encoder.decode(text.encode("utf-8"))
            if not self._recv_queue.full():
                self._recv_queue.put_nowait(decoded)
            else:
                log.warning("twitter.recv_queue_full")
        except (ValueError, UnicodeDecodeError) as exc:  # base65536 decode error
            log.debug("twitter.decode_error", error=str(exc))


__all__ = ["TwitterTransport"]
