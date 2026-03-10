# Messenger/Instagram Bridge — Reference

This document describes the simple HTTP bridge interface used by the
"bridge-mode" Messenger and Instagram transports.

Purpose
- Keep fragile authentication/scraping logic outside of the core Python
  repository.
- Provide a stable HTTP API the transports can call to send/receive
  raw tunnel bytes.

API Endpoints

- GET /health
  - Description: Simple health check. Returns 200 OK when the bridge is up.
  - Response: 200 OK, body: "ok"

- POST /send?transport=<name>
  - Description: Enqueue raw bytes to be delivered by the bridge via the
    target platform (Messenger, Instagram, etc.).
  - Query params:
    - transport: transport name (e.g., "messenger", "instagram").
  - Body: raw bytes (application/octet-stream).
  - Response: 200 OK on success, 4xx/5xx on error.

- GET /recv?transport=<name>&timeout=<seconds>
  - Description: Long-poll for the next available message for the given
    transport. Returns the raw bytes when available.
  - Query params:
    - transport: transport name (required)
    - timeout: seconds to wait before returning 204 (optional, default 60)
  - Responses:
    - 200 OK + application/octet-stream body: raw bytes message
    - 204 No Content: no message available within timeout

Security and Production Notes
- This example bridge is intentionally minimal and meant for local
  development and integration testing only.
- Production bridges MUST implement authentication, rate-limiting,
  durable storage, queue persistence, and robust error handling.
- Keep credentials and platform tokens out of source control. Use
  environment variables or a secrets manager.

Example Usage (curl)

Send bytes:

curl -X POST "http://127.0.0.1:17000/send?transport=messenger" \
  --data-binary @payload.bin \
  -H "Content-Type: application/octet-stream"

Receive (long-poll):

curl -X GET "http://127.0.0.1:17000/recv?transport=messenger&timeout=30"

Running the provided example
- The accompanying example bridge is a lightweight aiohttp app located at
  `bridge_example.py` in this package. It uses in-memory queues and is
  suitable for local development only.

See `bridge_example.py` for implementation details and comments.
