"""Example HTTP bridge for Messenger/Instagram transports.

This minimal aiohttp service exposes three endpoints used by the bridge-mode
transports in umbra:

- GET /health
- POST /send?transport=<name>
- GET /recv?transport=<name>&timeout=<seconds>

This service is intentionally small and designed for local development and
integration tests. It uses in-memory asyncio.Queues and should NOT be used in
production.
"""

from __future__ import annotations

import asyncio
import logging

from aiohttp import web

LOG = logging.getLogger("umbra.bridge.example")

# In-memory queues: transport_name -> asyncio.Queue[bytes]
QUEUES: dict[str, asyncio.Queue[bytes]] = {}


async def health(request: web.Request) -> web.Response:
    """Health check endpoint."""
    return web.Response(text="ok")


async def send(request: web.Request) -> web.Response:
    """Accept raw bytes and enqueue them for the named transport.

    Query params:
    - transport: required transport name (messenger, instagram, ...)
    """
    transport = request.query.get("transport")
    if not transport:
        return web.Response(status=400, text="missing transport parameter")

    body = await request.read()
    if not body:
        return web.Response(status=400, text="empty body")

    q = QUEUES.setdefault(transport, asyncio.Queue())
    await q.put(body)
    LOG.info("enqueued message for %s (size=%d)", transport, len(body))
    return web.Response(status=200, text="ok")


async def recv(request: web.Request) -> web.Response:
    """Long-poll for the next message for the named transport.

    Query params:
    - transport: required transport name
    - timeout: optional seconds to wait (default 60)
    """
    transport = request.query.get("transport")
    if not transport:
        return web.Response(status=400, text="missing transport parameter")

    try:
        timeout = float(request.query.get("timeout", "60"))
    except ValueError:
        timeout = 60.0

    q = QUEUES.setdefault(transport, asyncio.Queue())

    try:
        data = await asyncio.wait_for(q.get(), timeout=timeout)
    except TimeoutError:
        return web.Response(status=204)

    return web.Response(body=data, content_type="application/octet-stream")


def create_app() -> web.Application:
    """Create the aiohttp application for the example bridge."""
    app = web.Application()
    app.add_routes(
        [
            web.get("/health", health),
            web.post("/send", send),
            web.get("/recv", recv),
        ]
    )
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app = create_app()
    web.run_app(app, host="127.0.0.1", port=17000)
