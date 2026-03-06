"""Messenger transport — tunnels data through Facebook Messenger DMs.

Architecture
------------
Uses ``aiohttp`` to interact with the Facebook/Messenger internal web API.
Authentication is cookie-based: on first use, credentials are used to log in
via the mbasic.facebook.com form interface; the resulting session cookies are
persisted to ``<session_dir>/cookies.json`` for subsequent runs.

Receive is **poll-based**: a background task periodically fetches the thread
conversation and enqueues newly arrived messages.

Rate limits (conservative defaults):
  - 15 messages per minute (well within informal limits)
  - Max message size: 5 000 bytes (base65536 → ~10 000 chars, FB text limit is ~20 k)

Thread IDs
----------
``connect(address)`` accepts a Facebook **thread ID** or **numeric user ID**.
For 1-to-1 conversations the thread ID is typically the peer's numeric user ID.
Obtain it from the Messenger URL: ``https://www.messenger.com/t/<thread_id>``

Cookie bootstrap
----------------
On first run, provide ``username`` (email/phone) and ``password`` and the
transport performs a browser-emulated login to mbasic.facebook.com.  The
session cookies are saved to ``<session_dir>/cookies.json``.  All future runs
load directly from the cookie file, skipping the password exchange.

Alternatively, export cookies from your browser (using a "Cookie Editor"
extension) and save them as a JSON array to ``<session_dir>/cookies.json``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path
import re
from typing import Any

import anyio

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("messenger")
_QUEUE_DEPTH = 256

# mbasic Facebook endpoints (more stable than the JSON API)
_MBASIC_URL = "https://mbasic.facebook.com"
_MBASIC_MESSENGER_URL = "https://mbasic.messenger.com"
_LOGIN_URL = f"{_MBASIC_URL}/login/"
_THREAD_URL = f"{_MBASIC_MESSENGER_URL}/messages/thread/{{thread_id}}/"
_SEND_URL = f"{_MBASIC_MESSENGER_URL}/messages/send/"

# Headers that make requests look like a mobile browser
_MOBILE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# Regex to extract the fb_dtsg anti-CSRF token from a page
_DTSG_RE = re.compile(r'"DTSGInitialData"[^}]*"token"\s*:\s*"([^"]+)"')
# Regex to extract the jstok / fb_dtsg from mbasic pages
_DTSG_MBASIC_RE = re.compile(r'name="fb_dtsg" value="([^"]+)"')
# Regex to extract message text from mbasic thread HTML
_MSG_RE = re.compile(
    r'<div[^>]*data-sigil="message"[^>]*>\s*<div[^>]*>\s*<p>(.*?)</p>',
    re.DOTALL,
)
# Regex to extract message IDs to deduplicate
_MSG_ID_RE = re.compile(r'id="([a-zA-Z0-9_:.-]+)"[^>]*data-sigil="message"')


class MessengerTransport(BaseTransport):
    """Facebook Messenger DM transport.

    Routes tunnel data through Messenger Direct Messages using an
    aiohttp session with cookie-based authentication.

    Args:
        username:  Facebook email or phone number.
        password:  Facebook password (prefer env var
                   ``UMBRA_TRANSPORT_MESSENGER_PASSWORD``).
        session_dir: Directory where ``cookies.json`` is persisted.
        encoding:  Payload encoding (``"base65536"``, ``"base64"`` …).
        rate_limit: Token-bucket rate string (e.g. ``"15/minute"``).
        poll_interval: Seconds between inbox polls on the receive path.
        max_message_size: Maximum binary payload per DM (bytes).
        recv_timeout: Seconds ``recv()`` waits before raising.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/messenger/",
        encoding: str = "base65536",
        rate_limit: str = "15/minute",
        poll_interval: float = 3.0,
        max_message_size: int = 5_000,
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
        self._cookies_path = Path(session_dir) / "cookies.json"

        # Runtime state
        self._session: Any = None  # aiohttp.ClientSession
        self._thread_id: str = ""
        self._fb_dtsg: str = ""
        self._last_msg_ids: set[str] = set()

        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._poll_task: asyncio.Task[None] | None = None

    # ───────────────────────────────────────── Transport protocol ─────────────

    async def connect(self, address: str, **kwargs: object) -> None:
        """Open the Messenger transport to a peer thread.

        Args:
            address: Facebook thread ID or numeric user ID of the peer account.
                     Obtain from the Messenger URL:
                     ``https://www.messenger.com/t/<thread_id>``
        """
        try:
            import aiohttp
        except ImportError as exc:
            raise TransportError(
                "aiohttp is required for the Messenger transport. "
                "Install it with: uv add aiohttp --package umbra-transport-social"
            ) from exc

        self._thread_id = address
        log.info("messenger.connecting", thread=address)

        self._session = aiohttp.ClientSession(headers=_MOBILE_HEADERS)

        if self._cookies_path.exists():
            log.debug("messenger.loading_cookies", path=str(self._cookies_path))
            await self._load_cookies()
        else:
            if not self._username or not self._password:
                raise TransportError(
                    "Messenger transport requires username + password for first-time login. "
                    "Set them in [transport.messenger] or via env vars, "
                    "or pre-populate cookies.json from a browser session."
                )
            await self._login()

        # Fetch fb_dtsg token required for form submissions
        await self._refresh_dtsg()

        # Seed cursor so we don't replay old messages
        await self._seed_cursor()

        # Start background poll loop
        self._poll_task = asyncio.create_task(self._poll_loop())

        self._on_connected()
        log.info("messenger.connected", thread=address)

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        if len(data) > self._max_message_size:
            raise TransportError(
                f"Payload {len(data)} B exceeds max_message_size {self._max_message_size} B"
            )
        await self._rate_limiter.acquire()
        encoded = self._encoder.encode(data)
        text = encoded.decode("utf-8") if isinstance(encoded, bytes) else encoded
        await self._send_message(text)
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
        if self._session is not None:
            await self._session.close()
            self._session = None
        await super().close()
        log.info("messenger.closed")

    # ───────────────────────────────────────── Authentication ─────────────────

    async def _login(self) -> None:
        """Login to Facebook using mbasic interface.

        Performs a two-step login:
        1. GET login page to extract form tokens.
        2. POST credentials.
        Session cookies are persisted on success.
        """
        assert self._session is not None
        log.info("messenger.logging_in", username=self._username)
        try:
            # Step 1: Fetch login page for hidden form fields
            async with self._session.get(_LOGIN_URL) as resp:
                html = await resp.text()

            # Extract hidden fields (lsd, jazoest, etc.)
            form_data: dict[str, str] = {}
            for name in ("lsd", "jazoest", "m_ts", "li", "try_number", "unrecognized_tries"):
                m = re.search(rf'name="{re.escape(name)}" value="([^"]*)"', html)
                if m:
                    form_data[name] = m.group(1)

            form_data.update(
                {
                    "email": self._username,
                    "pass": self._password,
                    "login": "Log In",
                }
            )

            # Step 2: POST credentials
            async with self._session.post(
                _LOGIN_URL,
                data=form_data,
                allow_redirects=True,
            ) as resp:
                body = await resp.text()

            # Check for successful login by looking for user-specific content
            if "logout" not in body.lower() and "c_user" not in str(self._session.cookie_jar):
                raise TransportError(
                    "Messenger login failed — check your username and password."
                )

        except TransportError:
            raise
        except Exception as exc:
            raise TransportError(f"Messenger login request failed: {exc}") from exc

        await self._save_cookies()
        log.info("messenger.login_ok", username=self._username)

    async def _refresh_dtsg(self) -> None:
        """Fetch the fb_dtsg token from the Messenger page."""
        assert self._session is not None
        try:
            async with self._session.get(_MBASIC_MESSENGER_URL + "/") as resp:
                html = await resp.text()
            m = _DTSG_MBASIC_RE.search(html) or _DTSG_RE.search(html)
            if m:
                self._fb_dtsg = m.group(1)
                log.debug("messenger.dtsg_refreshed")
            else:
                log.warning("messenger.dtsg_not_found")
        except Exception as exc:
            log.warning("messenger.dtsg_refresh_error", error=str(exc))

    # ───────────────────────────────────────── Message operations ─────────────

    async def _send_message(self, text: str) -> None:
        """Send a text message to the current thread via mbasic."""
        assert self._session is not None
        try:
            data = {
                "body": text,
                "send": "Send",
                "fb_dtsg": self._fb_dtsg,
                "thread_id": self._thread_id,
            }
            async with self._session.post(
                _SEND_URL,
                data=data,
                allow_redirects=True,
            ) as resp:
                if resp.status >= 400:
                    raise TransportError(
                        f"Messenger send_message HTTP {resp.status}"
                    )
        except TransportError:
            raise
        except Exception as exc:
            self._record_error()
            raise TransportError(f"Messenger send_message failed: {exc}") from exc

    async def _fetch_thread(self) -> str:
        """Fetch mbasic thread HTML and return the page body."""
        assert self._session is not None
        url = _THREAD_URL.format(thread_id=self._thread_id)
        async with self._session.get(url) as resp:
            return await resp.text()

    async def _seed_cursor(self) -> None:
        """Populate _last_msg_ids with existing messages to avoid replaying them."""
        try:
            html = await self._fetch_thread()
            self._last_msg_ids = set(_MSG_ID_RE.findall(html))
            log.debug("messenger.cursor_seeded", count=len(self._last_msg_ids))
        except Exception as exc:
            log.debug("messenger.cursor_seed_error", error=str(exc))

    # ───────────────────────────────────────── Background polling ─────────────

    async def _poll_loop(self) -> None:
        """Background task: poll thread, decode new messages, enqueue them."""
        consecutive_errors = 0
        while self.is_connected:
            try:
                html = await self._fetch_thread()
                new_ids = set(_MSG_ID_RE.findall(html))
                added_ids = new_ids - self._last_msg_ids
                if added_ids:
                    # Extract text for newly seen message IDs
                    messages = _MSG_RE.findall(html)
                    for text in messages:
                        # Clean HTML entities and tags from the extracted text
                        clean = re.sub(r"<[^>]+>", "", text).strip()
                        clean = (
                            clean.replace("&amp;", "&")
                            .replace("&lt;", "<")
                            .replace("&gt;", ">")
                            .replace("&quot;", '"')
                            .replace("&#39;", "'")
                        )
                        if clean:
                            self._enqueue(clean)
                    self._last_msg_ids = new_ids
                consecutive_errors = 0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                consecutive_errors += 1
                self._record_error()
                backoff = min(10.0 * consecutive_errors, 120.0)
                log.warning(
                    "messenger.poll_error",
                    error=str(exc),
                    consecutive=consecutive_errors,
                    backoff=backoff,
                )
                await anyio.sleep(backoff)
                continue

            await anyio.sleep(self._poll_interval)

    # ───────────────────────────────────────── Cookie persistence ─────────────

    async def _save_cookies(self) -> None:
        """Persist aiohttp CookieJar to JSON."""
        assert self._session is not None
        cookies: list[dict[str, str]] = []
        for cookie in self._session.cookie_jar:
            cookies.append(
                {
                    "name": cookie.key,
                    "value": cookie.value,
                    "domain": cookie.get("domain", ""),
                    "path": cookie.get("path", "/"),
                }
            )
        self._cookies_path.write_text(json.dumps(cookies, indent=2), encoding="utf-8")
        log.debug("messenger.cookies_saved", path=str(self._cookies_path))

    async def _load_cookies(self) -> None:
        """Load previously saved cookies into the aiohttp session."""
        assert self._session is not None
        import yarl

        try:
            cookies_data = json.loads(self._cookies_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("messenger.cookies_load_error", error=str(exc))
            return

        for entry in cookies_data:
            domain = entry.get("domain") or ".facebook.com"
            # Ensure domain starts without a leading dot for yarl URL construction
            host = domain.lstrip(".")
            self._session.cookie_jar.update_cookies(
                {entry["name"]: entry["value"]},
                response_url=yarl.URL(f"https://{host}/"),
            )
        log.debug("messenger.cookies_loaded", count=len(cookies_data))

    def _enqueue(self, text: str) -> None:
        """Decode an encoded DM text and push raw bytes to recv queue."""
        try:
            decoded = self._encoder.decode(text.encode("utf-8"))
            if not self._recv_queue.full():
                self._recv_queue.put_nowait(decoded)
            else:
                log.warning("messenger.recv_queue_full")
        except Exception as exc:
            log.debug("messenger.decode_error", error=str(exc))


__all__ = ["MessengerTransport"]
