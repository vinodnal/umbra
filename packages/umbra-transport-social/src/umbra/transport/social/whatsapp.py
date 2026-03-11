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

import json
from pathlib import Path
from typing import Any

import anyio
import anyio.abc
from anyio.streams.buffered import BufferedByteReceiveStream

from umbra.common.config import WhatsAppConfig
from umbra.common.errors import TransportError
from umbra.common.logging import get_logger
from umbra.common.types import TransportId
from umbra.common.utils import TokenBucket
from umbra.core.encoding import get_encoder
from umbra.core.transport import BaseTransport

log = get_logger(__name__)

_TRANSPORT_ID = TransportId("whatsapp")
_LINE_MAX = 65536  # max bytes per JSON-RPC line from the bridge


class WhatsAppTransport(BaseTransport):
    """WhatsApp data transport via Baileys Node.js bridge.

    This transport sends each Umbra frame as a WhatsApp text message
    (encoded with base65536) or as a file attachment to a designated
    relay account.

    NOTE: This is a working stub. The Baileys bridge (TypeScript)
    must be built separately:
        cd packages/umbra-transport-social/bridge/whatsapp
        npm install && npm run build

    See docs/ARCHITECTURE.md §10 for the full WhatsApp bridge design.
    """

    config_model = WhatsAppConfig

    def __init__(
        self,
        phone: str = "",
        session_dir: str = "state/whatsapp/",
        encoding: str = "base65536",
        rate_limit: str = "6/minute",
        bridge_node_path: str = "node",
        bridge_script: str = "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js",
    ) -> None:
        super().__init__(_TRANSPORT_ID)
        self._phone = phone
        self._session_dir = session_dir
        self._encoder = get_encoder(encoding)
        self._rate_limiter = TokenBucket.from_rate_string(rate_limit)
        self._bridge_node = bridge_node_path
        self._bridge_script = bridge_script
        self._bridge: anyio.abc.Process | None = None
        self._bridge_stdout: BufferedByteReceiveStream | None = None
        self._recv_buf: list[bytes] = []
        self._call_counter = 0
        self._peer_phone = ""  # Remote phone number (set during connect)
        # RPC response tracking: call_id → (event, result_holder)
        self._pending_calls: dict[str, anyio.Event] = {}
        self._responses: dict[str, dict[str, Any]] = {}

    async def connect(self, address: str, **kwargs: object) -> None:
        """Connect to a peer WhatsApp account.

        Args:
            address: Peer's phone number in international format "+1234567890".

        Steps:
            1. Start (or attach to existing) Baileys bridge subprocess.
            2. Verify bridge is authenticated (QR code already scanned).
            3. Store peer phone for sending.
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
            self._bridge = await anyio.open_process(
                [self._bridge_node, str(script), "--session-dir", self._session_dir],
            )
        except FileNotFoundError as exc:
            raise TransportError(
                f"node.js not found at {self._bridge_node!r}. Install Node.js 18+."
            ) from exc

        assert self._bridge.stdout is not None
        self._bridge_stdout = BufferedByteReceiveStream(self._bridge.stdout)

        # Wait for bridge ready signal
        await self._wait_for_bridge_ready()
        self._on_connected()
        log.info("whatsapp.connected", peer=address)

    async def _wait_for_bridge_ready(self, timeout: float = 60.0) -> None:
        """Wait for the bridge to emit a 'ready' event."""
        assert self._bridge_stdout is not None
        try:
            with anyio.fail_after(timeout):
                while True:
                    raw = await self._bridge_stdout.receive_until(b"\n", _LINE_MAX)
                    if not raw:
                        raise TransportError("WhatsApp bridge exited before ready")
                    event = json.loads(raw.strip())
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

    async def send(self, data: bytes) -> None:
        self._ensure_connected()
        await self._rate_limiter.acquire()
        encoded = self._encoder.encode(data)
        msg = encoded.decode("utf-8") if isinstance(encoded, bytes) else encoded
        await self._bridge_call("send", {"to": self._peer_phone, "text": msg})
        self._record_sent(len(data))

    async def recv(self, max_bytes: int = 65535) -> bytes:
        self._ensure_connected()
        # Drain buffer
        if self._recv_buf:
            return self._recv_buf.pop(0)
        # Read from bridge stdout
        assert self._bridge_stdout is not None
        while True:
            raw = await self._bridge_stdout.receive_until(b"\n", _LINE_MAX)
            if not raw:
                return b""
            try:
                line = json.loads(raw.strip())
            except json.JSONDecodeError:
                continue
            # RPC response (has "id") — resolve any waiting _bridge_call
            rpc_id: str | None = line.get("id")
            if rpc_id is not None:
                self._responses[rpc_id] = line
                pending = self._pending_calls.get(rpc_id)
                if pending is not None:
                    pending.set()
                continue
            # Incoming message event → decode and return to caller
            if line.get("event") == "message":
                raw_text: str = line["data"]["text"]
                decoded = self._encoder.decode(raw_text.encode("utf-8"))
                self._record_received(len(decoded))
                return decoded

    async def _bridge_call(
        self, method: str, params: dict[str, Any], timeout: float = 15.0
    ) -> dict[str, Any]:
        """Send a JSON-RPC request to the bridge and await the response.

        The response is read by the concurrent ``recv()`` read loop: when it
        encounters a line with an ``"id"`` field it stores the payload in
        ``self._responses`` and fires the matching ``anyio.Event``.
        """
        self._call_counter += 1
        call_id = str(self._call_counter)
        event = anyio.Event()
        self._pending_calls[call_id] = event
        req = json.dumps({"id": call_id, "method": method, "params": params})
        assert self._bridge is not None and self._bridge.stdin is not None
        try:
            await self._bridge.stdin.send(req.encode() + b"\n")
            with anyio.fail_after(timeout):
                await event.wait()
        except TimeoutError as exc:
            raise TransportError(
                f"WhatsApp bridge '{method}' call timed out after {timeout}s"
            ) from exc
        finally:
            self._pending_calls.pop(call_id, None)
        result = self._responses.pop(call_id, {})
        if "error" in result:
            raise TransportError(f"WhatsApp bridge error: {result['error']}")
        return dict(result.get("result", {}))

    async def close(self) -> None:
        if self._bridge:
            try:
                if self._bridge.stdin:
                    await self._bridge.stdin.aclose()
                self._bridge.terminate()
                with anyio.move_on_after(5):
                    await self._bridge.wait()
            except (OSError, anyio.ClosedResourceError) as exc:  # subprocess I/O or closed stream
                log.debug("whatsapp.close_error", exc=str(exc))
            self._bridge = None
            self._bridge_stdout = None
        await super().close()
        log.debug("whatsapp.closed")
