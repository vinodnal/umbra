"""Messenger transport.

Routes tunnel data through Facebook Messenger direct messages via the
mbasic.facebook.com mobile interface using aiohttp session-cookie
authentication — no official API key required.

Architecture
------------
    Credentials → aiohttp session → mbasic login → cookie jar persisted
    send()  → POST message to conversation thread
    recv()  ← background poll task → GET thread page, parse new messages
               asyncio.Queue[bytes]

Authentication flow
-------------------
1. GET https://mbasic.facebook.com/login  → scrape login form + CSRF token
2. POST credentials + CSRF token          → session cookies stored in jar
3. Cookies persisted to ``<session_dir>/cookies.json`` for reuse

Sending
-------
- GET https://mbasic.facebook.com/messages/thread/<thread_id>/
  → extract reply form action + ``fb_dtsg`` CSRF token
- POST to the extracted form action with message text

Receiving
---------
- Background task polls thread page every ``poll_interval`` seconds
- Parses message elements, filters messages from peer (not self)
- New messages decoded from base65536 and pushed to ``asyncio.Queue``

Rate limits
-----------
15 messages / minute (conservative — Messenger has no published DM limit)

Two Facebook accounts are required
------------------------------------
- **Client account** — authenticates, sends DMs to the relay
- **Server/relay account** — same transport on the other side, polls for DMs

``connect(address)`` — *address* is the numeric Facebook user ID (string) of
the peer account, e.g. ``"100005475062230"``.  Alternatively it can be the
Messenger thread ID in ``t_<id>`` format.
"""

from __future__ import annotations

import asyncio
import contextlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Any

import anyio

from umbra.common.errors import TransportDisconnectedError, TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.transport.social.base import SocialTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("messenger")
_MBASIC_URL = "https://mbasic.facebook.com"
_LOGIN_URL = f"{_MBASIC_URL}/login"
_THREAD_URL = f"{_MBASIC_URL}/messages/thread"
_QUEUE_DEPTH = 256


# ── HTML parsing helpers ───────────────────────────────────────────────────────


class _FormParser(HTMLParser):
    """Extract hidden input fields and form action from an HTML form."""

    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, str] = {}
        self.action: str = ""
        self._in_form = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "form":
            self._in_form = True
            self.action = a.get("action", "") or ""
        if tag == "input" and self._in_form:
            name = a.get("name", "")
            value = a.get("value", "") or ""
            if name:
                self.fields[name] = value

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._in_form = False


def _parse_form(html: str) -> tuple[str, dict[str, str]]:
    """Return (action, hidden_fields) from the first <form> in *html*."""
    parser = _FormParser()
    parser.feed(html)
    return parser.action, parser.fields


# ── Transport ─────────────────────────────────────────────────────────────────


class MessengerTransport(SocialTransport):
    """Facebook Messenger DM transport.

    Tunnels binary data through Facebook Messenger Direct Messages via the
    mbasic.facebook.com HTML interface.  No official API key required.

    See module docstring for full architecture and constraints.
    """

    def __init__(
        self,
        username: str = "",
        password: str = "",
        session_dir: str = "state/messenger/",
        encoding: str = "base65536",
        rate_limit: str = "15/minute",
        max_message_size: int = 9_000,
        recv_timeout: float = 300.0,
        poll_interval: float = 3.0,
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
        self._cookies_path = Path(session_dir) / "cookies.json"

        # Runtime state — set in _platform_setup
        self._http: Any = None  # aiohttp.ClientSession
        self._thread_id: str = ""
        self._own_uid: str = ""
        self._poll_task: asyncio.Task[None] | None = None
        self._last_message_id: str | None = None

    # ── SocialTransport hooks ─────────────────────────────────────────────────

    async def _platform_setup(self, address: str, **kwargs: Any) -> None:  # noqa: ANN401
        """Authenticate with Facebook and start background polling.

        Args:
            address: Numeric Facebook user ID or ``t_<thread_id>`` of the peer.
        """
        try:
            import aiohttp
        except ImportError as exc:
            raise TransportError(
                "aiohttp is required for MessengerTransport. "
                "Install it with: uv add aiohttp --package umbra-transport-social"
            ) from exc

        self._thread_id = address
        log.info("messenger.connecting", peer=address)

        jar = aiohttp.CookieJar()
        self._http = aiohttp.ClientSession(
            cookie_jar=jar,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Linux; Android 10; Mobile) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Mobile Safari/537.36"
                ),
            },
        )

        # Load existing cookies or perform login
        if self._cookies_path.exists():
            await self._load_cookies(jar)
            log.debug("messenger.cookies_loaded", path=str(self._cookies_path))
        else:
            if not self._username or not self._password:
                raise TransportError(
                    "Messenger transport requires username + password for first-time login. "
                    "Set them in [transport.messenger] or via env vars."
                )
            await self._login()

        # Seed cursor to avoid replaying old messages
        await self._seed_cursor()

        # Start background poller
        self._poll_task = asyncio.create_task(self._poll_loop())
        log.info("messenger.connected", peer=address)

    async def _platform_send(self, encoded: str) -> None:
        """Post *encoded* text to the Messenger thread."""
        assert self._http is not None
        thread_url = f"{_THREAD_URL}/{self._thread_id}/"
        try:
            async with self._http.get(thread_url) as resp:
                html = await resp.text()
        except Exception as exc:
            self._record_error()
            raise TransportError(f"Messenger thread GET failed: {exc}") from exc

        action, fields = _parse_form(html)
        if not action:
            raise TransportError("Messenger: could not find reply form in thread page")

        # Build absolute URL if action is relative
        post_url = action if action.startswith("http") else f"{_MBASIC_URL}{action}"
        fields["body"] = encoded

        try:
            async with self._http.post(post_url, data=fields) as resp:
                if resp.status not in (200, 302):
                    raise TransportError(f"Messenger send failed with HTTP {resp.status}")
        except TransportError:
            raise
        except Exception as exc:
            self._record_error()
            raise TransportError(f"Messenger send POST failed: {exc}") from exc

        self._record_sent(len(encoded.encode()))

    async def _platform_close(self) -> None:
        """Cancel the poll task and close the aiohttp session."""
        if self._poll_task is not None:
            self._poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poll_task
            self._poll_task = None
        if self._http is not None:
            await self._http.close()
            self._http = None
        log.info("messenger.closed")

    # ── Authentication ────────────────────────────────────────────────────────

    async def _login(self) -> None:
        """Perform interactive login via mbasic.facebook.com and persist cookies."""
        assert self._http is not None
        try:
            async with self._http.get(_LOGIN_URL) as resp:
                html = await resp.text()
        except Exception as exc:
            raise TransportError(f"Messenger login page GET failed: {exc}") from exc

        action, fields = _parse_form(html)
        if not action:
            raise TransportError("Messenger: could not find login form")

        login_url = action if action.startswith("http") else f"{_MBASIC_URL}{action}"
        fields["email"] = self._username
        fields["pass"] = self._password

        try:
            async with self._http.post(login_url, data=fields, allow_redirects=True) as resp:
                body = await resp.text()
                if "checkpoint" in resp.url.path or "login" in resp.url.path:
                    raise TransportError(
                        "Messenger login failed — incorrect credentials or checkpoint required. "
                        "Complete the Facebook checkpoint in a browser first."
                    )
                if resp.status not in (200, 302):
                    raise TransportError(f"Messenger login returned HTTP {resp.status}")
                # Extract own user ID from page body
                uid_match = re.search(r'"USER_ID":"(\d+)"', body)
                if uid_match:
                    self._own_uid = uid_match.group(1)
        except TransportError:
            raise
        except Exception as exc:
            raise TransportError(f"Messenger login POST failed: {exc}") from exc

        await self._save_cookies()
        log.info("messenger.login_ok", username=self._username)

    async def _save_cookies(self) -> None:
        assert self._http is not None
        cookies: list[dict[str, str]] = []
        for cookie in self._http.cookie_jar:
            cookies.append(
                {
                    "name": cookie.key,
                    "value": cookie.value,
                    "domain": cookie.get("domain", ""),
                    "path": cookie.get("path", "/"),
                }
            )
        self._cookies_path.write_text(json.dumps(cookies, indent=2), encoding="utf-8")

    async def _load_cookies(self, jar: Any) -> None:  # noqa: ANN401
        import aiohttp

        try:
            data = json.loads(self._cookies_path.read_text(encoding="utf-8"))
            for c in data:
                jar.update_cookies(
                    {c["name"]: c["value"]},
                    response_url=aiohttp.client.URL(  # type: ignore[attr-defined]
                        f"https://{c.get('domain', '.facebook.com').lstrip('.')}"
                    ),
                )
        except Exception as exc:
            log.warning("messenger.cookie_load_error", error=str(exc))

    # ── Cursor seeding ────────────────────────────────────────────────────────

    async def _seed_cursor(self) -> None:
        """Fetch the latest message ID to avoid replaying history on startup."""
        assert self._http is not None
        try:
            thread_url = f"{_THREAD_URL}/{self._thread_id}/"
            async with self._http.get(thread_url) as resp:
                html = await resp.text()
            msgs = _parse_messages(html)
            if msgs:
                self._last_message_id = msgs[-1]["id"]
                log.debug("messenger.cursor_seeded", last_id=self._last_message_id)
        except Exception as exc:
            log.debug("messenger.cursor_seed_error", error=str(exc))

    # ── Background polling ────────────────────────────────────────────────────

    async def _poll_loop(self) -> None:
        """Background task: poll thread page and enqueue new peer messages."""
        consecutive_errors = 0
        while self._connected:
            try:
                assert self._http is not None
                thread_url = f"{_THREAD_URL}/{self._thread_id}/"
                async with self._http.get(thread_url) as resp:
                    html = await resp.text()

                msgs = _parse_messages(html)
                new_msgs = _filter_new(msgs, self._last_message_id, self._own_uid)
                for msg in new_msgs:
                    self._enqueue(msg["text"])
                    self._last_message_id = msg["id"]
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
                with contextlib.suppress(asyncio.CancelledError):
                    await anyio.sleep(backoff)
                continue

            with contextlib.suppress(asyncio.CancelledError):
                await anyio.sleep(self._poll_interval)

    # ── recv override: propagate disconnection ────────────────────────────────

    async def recv(self, max_bytes: int = 65535) -> bytes:
        """Block until a message arrives from Messenger."""
        if not self._connected:
            raise TransportDisconnectedError(str(self._transport_id))
        try:
            data = await asyncio.wait_for(self._recv_queue.get(), timeout=self._recv_timeout)
        except TimeoutError:
            raise TransportDisconnectedError(
                f"{self._transport_id}: recv timed out after {self._recv_timeout}s"
            ) from None
        return data[:max_bytes]


# ── HTML message parsing helpers ───────────────────────────────────────────────


class _MessageParser(HTMLParser):
    """Lightweight parser for mbasic thread pages.

    Extracts message text and author info from the mbasic message list.
    Each message block looks roughly like::

        <div data-sigil="message">
          <div>Sender Name</div>
          <div>message text here</div>
        </div>
    """

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[dict[str, str]] = []
        self._depth = 0
        self._capture = False
        self._current: dict[str, str] = {}
        self._current_text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        sigil = a.get("data-sigil", "")
        if sigil == "message":
            self._capture = True
            self._current = {
                "id": a.get("data-store", "").replace('"', "") or str(len(self.messages)),
                "author": "",
                "text": "",
            }
            self._depth = 0
        if self._capture:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self._capture:
            self._depth -= 1
            if self._depth == 0:
                self._current["text"] = self._current_text.strip()
                self.messages.append(self._current)
                self._capture = False
                self._current_text = ""

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._current_text += data


def _parse_messages(html: str) -> list[dict[str, str]]:
    """Parse mbasic thread HTML and return a list of message dicts."""
    parser = _MessageParser()
    parser.feed(html)
    return parser.messages


def _filter_new(
    messages: list[dict[str, str]],
    last_seen_id: str | None,
    own_uid: str,
) -> list[dict[str, str]]:
    """Return messages newer than *last_seen_id* not sent by *own_uid*.

    Messages are assumed to arrive in chronological order (oldest first).
    All messages up to and including *last_seen_id* are skipped, so that
    replaying old messages after restart is avoided.
    """
    result: list[dict[str, str]] = []
    past_cursor = last_seen_id is None  # If no cursor yet, all messages are new
    for msg in messages:
        if not past_cursor:
            if msg["id"] == last_seen_id:
                past_cursor = True
            continue
        # Skip our own messages (author field contains own UID when available)
        if own_uid and own_uid in msg.get("author", ""):
            continue
        result.append(msg)
    return result


__all__ = ["MessengerTransport"]
