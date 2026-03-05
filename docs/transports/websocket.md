# WebSocket Transport (`raw-ws`)

The WebSocket transport tunnels Umbra traffic over a WebSocket connection (`ws://`
or `wss://`). WebSocket traffic is indistinguishable from live-reload connections,
game networking, and chat applications, making it effective against shallow DPI.

Combine with `wss://` and a valid TLS certificate for the best evasion profile.

## Address Format

```
ws://host/path
wss://host/path
```

Examples:
- `wss://relay.example.com/umbra`
- `ws://127.0.0.1:8080/ws`

## Configuration (`umbra.toml`)

```toml
[transport.raw-ws]
address     = "wss://relay.example.com/umbra"
subprotocol = "umbra.v1"             # WebSocket subprotocol header
headers     = { "X-Forwarded-For" = "1.2.3.4" }  # Extra HTTP headers
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `subprotocol` | `"umbra.v1"` | WebSocket `Sec-WebSocket-Protocol` header value |
| `headers` | `{}` | Additional HTTP headers (e.g., `Host` for domain fronting) |

## Domain Fronting with WebSocket

You can override the `Host` header to perform domain fronting through CDNs that
support WebSocket proxying:

```python
await transport.connect(
    "wss://cdn-ip.example.com/umbra",
    headers={"Host": "relay.example.com"},
)
```

## Usage

```python
from umbra.transport.raw.websocket import WebSocketTransport

transport = WebSocketTransport()
await transport.connect(
    "wss://relay.example.com/umbra",
    subprotocol="umbra.v1",
)
await transport.send(b"data")
data = await transport.recv()
await transport.close()
```

## Server Integration

The WebSocket transport is **client-only** in the current implementation. To serve
incoming WebSocket connections, deploy an Umbra server behind a reverse proxy (nginx,
Caddy) that handles the WebSocket upgrade:

```nginx
location /umbra {
    proxy_pass          http://127.0.0.1:9001;
    proxy_http_version  1.1;
    proxy_set_header    Upgrade    $http_upgrade;
    proxy_set_header    Connection "upgrade";
}
```

## Protocol Details

- Uses the `websockets` Python library (asyncio-native client)
- Ping interval: 30 s (keep-alive)
- Binary messages are used for all Umbra frames
- Buffering: incoming messages are buffered in a `bytearray` and consumed in
  `max_bytes` chunks, preserving the stream abstraction

## Limitations

| Feature | Support |
|---------|---------|
| DPI evasion | ✅ Looks like WebSocket |
| Server-side listener | ❌ Client-only (use reverse proxy) |
| Header injection | ✅ |
| Domain fronting | ✅ via `Host` header |

## When to Use

Use the WebSocket transport when:
- The target environment allows WebSocket connections (common in corporate firewalls)
- You can deploy behind an existing HTTPS server
- You want a lower-overhead alternative to TLS for same-host tunneling
