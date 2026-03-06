"""WhatsApp transport — tunnels data through WhatsApp messages.

Architecture:
  Python ←─ JSON-RPC over stdin/stdout ─→ Node.js Baileys bridge

The Baileys bridge (packages/umbra-transport-social/bridge/whatsapp/) handles
the WhatsApp Web protocol. Python manages the IPC subprocess and the
higher-level encoding/rate-limiting.

Encoding: base65536 (uses supplementary Unicode codepoints → looks like text),
          or file_attachment (sends payload as a fake JPEG document).

Rate limits (conservative defaults):
  - 6 messages per minute per conversation
  - Burst of 6 (token bucket)
  - Max message size: 60 KB

Bridge IPC protocol (JSON lines over stdin/stdout):
  → {"id": "1", "method": "send", "params": {"to": "+1234567890", "text": "..."}}
  ← {"id": "1", "result": {"status": "sent", "messageId": "..."}}
  ← {"event": "message", "data": {"from": "+1234567890", "text": "..."}}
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

_TRANSPORT_ID = TransportId("whatsapp")
_QUEUE_DEPTH = 256
_CALL_TIMEOUT = 30.0  # seconds to wait for a bridge RPC response


class WhatsAppTransport(BaseTransport):
    """WhatsApp data transport via Baileys Node.js bridge.

    This transport sends each Umbra frame as a WhatsApp text message
    (encoded with base65536) or as a file attachment to a designated
    relay account.

    The Baileys bridge (TypeScript) must be built separately before use:
        cd packages/umbra-transport-social/bridge/whatsapp
        npm install && npm run build

    Bridge IPC:
        Each outgoing call creates an asyncio.Future stored in ``_pending_calls``.
        A background ``_reader_task`` reads all bridge stdout lines; RPC responses
        (carrying an ``"id"`` field) resolve or reject the corresponding Future,
        while inbound message events are decoded and enqueued for ``recv()``.

    See docs/ARCHITECTURE.md §10 for the full WhatsApp bridge design.
    """

    def __init__(
        self,
        phone: str = "",
        session_dir: str = "state/whatsapp/",
        encoding: str = "base65536",
        rate_limit: str = "6/minute",
        max_message_size: int = 60_000,
        recv_timeout: float = 300.0,
        bridge_node_path: str = "node",
        bridge_script: str = "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js",
        bridge_timeout: float = 60.0,
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._phone = phone
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._max_message_size = max_message_size
        self._recv_timeout = recv_timeout
        self._bridge_node = bridge_node_path
        self._bridge_script = bridge_script
        self._bridge_timeout = bridge_timeout

        self._bridge: asyncio.subprocess.Process | None = None
        self._recv_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=_QUEUE_DEPTH)
        self._pending_calls: dict[str, asyncio.Future[Any]] = {}
        self._call_counter = 0
        self._peer_phone = ""
        self._reader_task: asyncio.Task[None] | None = None

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect to a peer WhatsApp account.

        Args:
            address: Peer's phone number in international format "+1234567890".

        Steps:
            1. Start Baileys bridge subprocess.
            2. Wait for bridge to become ready (QR code already scanned).
            3. Start background reader task for responses and incoming events.
        """
        self._peer_phone = address
        log.info("whatsapp.connecting", peer=address)

        script = Path(self._bridge_script)
        if not script.exists():
            raise TransportError(
                f"WhatsApp bridge script not found at {script}. "
                "Run: cd packages/umbra-transport-social/bridge/whatsapp && npm run build"
            )

        try:
            self._bridge = await asyncio.create_subprocess_exec(
                self._bridge_node,
                str(script),
                "--session-dir",
                self._session_dir,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise TransportError(
                f"node.js not found at {self._bridge_node!r}. Install Node.js 18+."
            ) from exc

        # Wait for bridge ready signal (reads stdout until "ready" event)
        await self._wait_for_bridge_ready(timeout=self._bridge_timeout)

        # Now start the background reader that handles all further stdout traffic
        self._reader_task = asyncio.create_task(self._reader_loop())

        self._on_connected()
        log.info("whatsapp.connected", peer=address)

    async def _wait_for_bridge_ready(self, timeout: float = 60.0) -> None:
        """Read bridge stdout until a ``"ready"`` event is received.

        QR code events are logged so the operator can scan them.
        """
        assert self._bridge and self._bridge.stdout
        try:
            with anyio.fail_after(timeout):
                while True:
                    line = await self._bridge.stdout.readline()
                    if not line:
                        raise TransportError("WhatsApp bridge exited before ready")
                    try:
                        event = json.loads(line.decode().strip())
                    except json.JSONDecodeError:
                        continue
                    if event.get("event") == "ready":
                        return
                    if event.get("event") == "qr":
                        log.info(
                            "whatsapp.qr_code",
                            message="Scan the QR code in your WhatsApp app",
                            qr=event.get("data", {}).get("qr", ""),
                        )
        except TimeoutError as exc:
            raise TransportError("WhatsApp bridge did not become ready in time") from exc

    async def _reader_loop(self) -> None:
        """Background task: read all bridge stdout, dispatch responses and events.

        - JSON objects with an ``"id"`` field are RPC responses; they resolve
          or reject the corresponding Future in ``_pending_calls``.
        - JSON objects with an ``"event": "message"`` field are incoming tunnel
          frames; they are decoded and pushed onto ``_recv_queue``.
        - All other events (status updates, etc.) are logged at debug level.
        """
        assert self._bridge and self._bridge.stdout
        while True:
            line = await self._bridge.stdout.readline()
            if not line:
                # Bridge process exited
                log.warning("whatsapp.bridge_stdout_eof")
                self._reject_pending_calls(TransportError("WhatsApp bridge process exited"))
                break
            try:
                msg: dict[str, Any] = json.loads(line.decode().strip())
            except json.JSONDecodeError:
                continue

            if "id" in msg:
                # RPC response
                future = self._pending_calls.pop(str(msg["id"]), None)
                if future and not future.done():
                    if "error" in msg:
                        future.set_exception(
                            TransportError(f"Bridge RPC error: {msg['error']}")
                        )
                    else:
                        future.set_result(msg.get("result"))
            elif msg.get("event") == "message":
                raw_text: str = msg.get("data", {}).get("text", "")
                if raw_text:
                    try:
                        decoded = self._encoder.decode(raw_text.encode("utf-8"))
                        self._record_received(len(decoded))
                        if not self._recv_queue.full():
                            self._recv_queue.put_nowait(decoded)
                        else:
                            log.warning("whatsapp.recv_queue_full")
                    except Exception as exc:
                        log.debug("whatsapp.decode_error", error=str(exc))
            else:
                log.debug("whatsapp.bridge_event", event=msg.get("event"), data=msg)

    def _reject_pending_calls(self, exc: Exception) -> None:
        """Cancel all in-flight RPC calls with the given exception."""
        for future in self._pending_calls.values():
            if not future.done():
                future.set_exception(exc)
        self._pending_calls.clear()

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        if len(data) > self._max_message_size:
            raise TransportError(
                f"Payload {len(data)} B exceeds max_message_size {self._max_message_size} B"
            )
        await self._rate_limiter.acquire()
        encoded = self._encoder.encode(data)
        msg = encoded.decode("utf-8") if isinstance(encoded, bytes) else encoded
        await self._bridge_call("send", {"to": self._peer_phone, "text": msg})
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

    async def _bridge_call(self, method: str, params: dict[str, Any]) -> Any:  # noqa: ANN401
        """Send a JSON-RPC request to the bridge and await the response.

        Creates an asyncio.Future stored in ``_pending_calls``; the
        ``_reader_loop`` resolves it when the matching response arrives.

        Raises:
            TransportError: if the bridge returns an error or times out.
        """
        self._call_counter += 1
        call_id = str(self._call_counter)
        loop = asyncio.get_event_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self._pending_calls[call_id] = future

        req = json.dumps({"id": call_id, "method": method, "params": params})
        assert self._bridge and self._bridge.stdin
        self._bridge.stdin.write(req.encode() + b"\n")
        await self._bridge.stdin.drain()

        try:
            return await asyncio.wait_for(future, timeout=_CALL_TIMEOUT)
        except TimeoutError:
            self._pending_calls.pop(call_id, None)
            raise TransportError(
                f"WhatsApp bridge RPC timeout for method={method!r}"
            ) from None

    async def close(self) -> None:
        if self._reader_task is not None:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task
            self._reader_task = None

        self._reject_pending_calls(TransportError("Transport closed"))

        if self._bridge:
            try:
                if self._bridge.stdin:
                    self._bridge.stdin.close()
                self._bridge.terminate()
                await asyncio.wait_for(self._bridge.wait(), timeout=5)
            except Exception as exc:
                log.debug("whatsapp.bridge_terminate_error", error=str(exc))
            self._bridge = None

        await super().close()
        log.debug("whatsapp.closed")
