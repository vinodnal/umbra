"""Simple WebRTC signaling server for Umbra WebRTC transport.

Provides HTTP endpoints for SDP offer/answer exchange and ICE
candidate forwarding between WebRTC peers.

Endpoints:
    POST /offer           Submit an SDP offer; blocks until answer arrives.
    POST /answer/<id>     Submit an SDP answer for a pending offer.
    GET  /wait/<id>       Long-poll for a pending offer (answerer side).

Usage:
    import asyncio
    from umbra.transport.webrtc.signaling import WebRTCSignalingServer

    server = WebRTCSignalingServer(host="0.0.0.0", port=8090)
    await server.start()

Requirements: aiohttp >= 3.9
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
import uuid

from umbra.common.logging import get_logger

log = get_logger(__name__)


@dataclass
class _PendingOffer:
    peer_id: str
    sdp: str
    offer_type: str
    candidates: list[dict[str, Any]] = field(default_factory=list)
    answer_event: asyncio.Event = field(default_factory=asyncio.Event)
    answer: dict[str, Any] | None = None


class WebRTCSignalingServer:
    """Lightweight HTTP signaling server.

    Peers use HTTP POST /offer to submit their SDP offer; the answerer
    calls GET /wait to retrieve the offer and POST /answer/<id> to
    return the answer.

    Args:
        host: IP to bind.
        port: Port to bind (default 8090).
        offer_timeout: Seconds to wait for an answer before expiring (default 60).
    """

    def __init__(
        self,
        host: str = "0.0.0.0",  # noqa: S104
        port: int = 8090,
        offer_timeout: float = 60.0,
    ) -> None:
        self._host = host
        self._port = port
        self._offer_timeout = offer_timeout
        self._pending: dict[str, _PendingOffer] = {}
        self._runner: Any = None

    async def start(self) -> None:
        try:
            from aiohttp import web  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "WebRTC signaling server requires aiohttp: pip install aiohttp"
            ) from exc

        app = web.Application()
        app.router.add_post("/offer", self._handle_offer)
        app.router.add_post("/answer/{peer_id}", self._handle_answer)
        app.router.add_get("/wait", self._handle_wait)

        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self._host, self._port, reuse_address=True)
        await site.start()
        log.info("signaling.started", bind=f"{self._host}:{self._port}")

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None
        log.info("signaling.stopped")

    # ────────────────────────────────────────── HTTP handlers ────────────────

    async def _handle_offer(self, request: Any) -> Any:  # noqa: ANN401
        from aiohttp import web  # type: ignore[import-untyped]

        body = await request.json()
        peer_id: str = body.get("peer_id") or str(uuid.uuid4())[:8]
        sdp: str = body["sdp"]
        offer_type: str = body.get("type", "offer")

        pending = _PendingOffer(peer_id=peer_id, sdp=sdp, offer_type=offer_type)
        pending.candidates = body.get("candidates", [])
        self._pending[peer_id] = pending

        log.debug("signaling.offer_received", peer_id=peer_id)

        # Wait for answerer to respond
        try:
            await asyncio.wait_for(pending.answer_event.wait(), timeout=self._offer_timeout)
        except TimeoutError:
            self._pending.pop(peer_id, None)
            return web.json_response({"error": "timeout waiting for answer"}, status=408)

        self._pending.pop(peer_id, None)
        return web.json_response(pending.answer)

    async def _handle_answer(self, request: Any) -> Any:  # noqa: ANN401
        from aiohttp import web  # type: ignore[import-untyped]

        peer_id = request.match_info["peer_id"]
        body = await request.json()

        pending = self._pending.get(peer_id)
        if not pending:
            return web.json_response({"error": "unknown peer_id"}, status=404)

        pending.answer = body
        pending.answer_event.set()
        log.debug("signaling.answer_received", peer_id=peer_id)
        return web.json_response({"status": "ok"})

    async def _handle_wait(self, request: Any) -> Any:  # noqa: ANN401
        """Long-poll: returns the first available offer."""
        from aiohttp import web  # type: ignore[import-untyped]

        deadline = asyncio.get_event_loop().time() + 30.0
        while asyncio.get_event_loop().time() < deadline:
            for peer_id, pending in self._pending.items():
                if pending.answer is None:
                    return web.json_response(
                        {
                            "peer_id": peer_id,
                            "sdp": pending.sdp,
                            "type": pending.offer_type,
                            "candidates": pending.candidates,
                        }
                    )
            await asyncio.sleep(0.5)

        return web.json_response({"status": "no_offer"}, status=204)
