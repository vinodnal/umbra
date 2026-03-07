# Umbra REST API Reference

Umbra exposes a REST API (and a WebSocket events endpoint) for programmatic control, monitoring,
and integration with external tooling.

## Interactive documentation

The API ships with two auto-generated interactive UIs built from the OpenAPI schema:

| UI | URL (default) | Description |
|----|--------------|-------------|
| Swagger UI | `http://127.0.0.1:8081/docs` | Try endpoints directly in the browser |
| ReDoc | `http://127.0.0.1:8081/redoc` | Clean, readable reference |
| OpenAPI JSON | `http://127.0.0.1:8081/openapi.json` | Raw schema for codegen |

The listen address is configured via `umbra.toml` under `[api] listen`:

```toml
[api]
listen = "127.0.0.1:8081"
```

> **Note:** The API is embedded directly inside the server and client daemons — it starts automatically when either daemon starts (`api.enabled = true` in config). There is no separate API process.

---

## Authentication

All `/api/v1/*` endpoints require an API key when `api.api_key` is set in config.
Pass it as an HTTP header:

```http
X-API-Key: <your-api-key>
```

Requests without a valid key return **401 Unauthorized**.

The `/health` endpoint is **always public** (no key required).

---

## Base URL

```
http://<api.listen>
```

Default: `http://127.0.0.1:8081`

All REST endpoints are prefixed with `/api/v1/`.

---

## Endpoints

### Health

#### `GET /health`

Liveness probe. No authentication required.

**Response 200**
```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

---

### Tunnel

#### `GET /api/v1/status`

Returns the current tunnel state and per-transport statistics.

**Response 200** — `TunnelStatusResponse`
```json
{
  "state": "running",
  "uptime": "2h 15m",
  "active_sessions": 3,
  "active_streams": 12,
  "bytes_sent": 104857600,
  "bytes_received": 52428800,
  "transports": [
    {
      "name": "raw-tcp",
      "status": "connected",
      "bytes_sent": 104857600,
      "bytes_received": 52428800,
      "latency_ms": 12.4,
      "connected_at": "2025-01-15T10:00:00Z"
    }
  ]
}
```

Possible `state` values: `stopped`, `starting`, `running`, `reconnecting`, `failed`.

---

#### `GET /api/v1/stats`

Returns aggregated numeric stats suitable for dashboards and monitoring.

**Query parameters**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| — | — | — | No parameters |

**Response 200** — `StatsResponse`
```json
{
  "state": "running",
  "uptime_seconds": 8100.0,
  "active_sessions": 3,
  "active_streams": 12,
  "bytes_sent": 104857600,
  "bytes_received": 52428800,
  "bytes_sent_human": "100.0 MB",
  "bytes_received_human": "50.0 MB"
}
```

---

#### `GET /api/v1/sessions`

Lists all active tunnel sessions (server mode only).

**Response 200** — `SessionModel[]`
```json
[
  {
    "session_id": "a1b2c3d4",
    "client_fingerprint": "SHA256:abc123...",
    "transport": "raw-tcp",
    "remote_addr": "203.0.113.42:51234",
    "active_streams": 4,
    "bytes_sent": 1048576,
    "bytes_received": 524288,
    "uptime": "5m 30s"
  }
]
```

Returns `[]` when running in client mode or when no sessions are active.

---

#### `POST /api/v1/stop`

Initiates a graceful daemon shutdown.

**Response 200** — `OkResponse`
```json
{
  "message": "Shutdown initiated"
}
```

---

### Configuration

#### `GET /api/v1/config`

Returns the current running configuration (safe subset — no secrets).

**Response 200** — `ConfigResponse`
```json
{
  "mode": "server",
  "socks_listen": "127.0.0.1:1080",
  "server_listen": "0.0.0.0:443",
  "transports": ["raw-tcp", "raw-tls", "raw-ws"]
}
```

---

### Keys

#### `GET /api/v1/keys/public`

Returns the server's Noise IK public key (hex, base64, and SHA-256 fingerprint).

**Response 200** — `KeyInfoResponse`
```json
{
  "public_key": "aabbcc...",
  "fingerprint": "SHA256:xyzABC+...",
  "b64": "base64:qrs..."
}
```

**Response 404** — Server daemon is not running.

---

### Transports

#### `GET /api/v1/transports`

Lists all installed and registered transport plugins.

**Response 200** — `TransportInfoModel[]`
```json
[
  { "name": "raw-tcp",   "installed": true },
  { "name": "raw-tls",   "installed": true },
  { "name": "raw-ws",    "installed": true },
  { "name": "webrtc",    "installed": true },
  { "name": "dns",       "installed": true },
  { "name": "twitter",   "installed": true }
]
```

---

### Monitoring

#### `GET /api/v1/logs`

Returns recent log entries from the in-memory ring buffer (last 1 000 entries).

**Query parameters**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `n` | integer | `50` | Maximum entries to return |
| `level` | string | `info` | Minimum log level (`trace`, `debug`, `info`, `warn`, `error`) |

**Response 200** — `LogsResponse`
```json
{
  "logs": [
    {
      "timestamp": "2025-01-15T10:05:30.123Z",
      "level": "info",
      "message": "session.accepted",
      "event": "session.accepted"
    }
  ],
  "total": 1
}
```

---

#### `GET /metrics`

Prometheus text-format metrics endpoint.
Only available when `metrics.enabled = true` in `umbra.toml` and `prometheus_client` is installed.

**Response 200** — `text/plain; version=0.0.4` (Prometheus exposition format)

---

## WebSocket events

### `WS /ws/events`

Real-time event stream. Connect with any WebSocket client:

```javascript
const ws = new WebSocket('ws://127.0.0.1:8081/ws/events');
ws.onmessage = (e) => console.log(JSON.parse(e.data));
```

**Authentication** — pass the API key as a query parameter:
```
ws://127.0.0.1:8081/ws/events?api_key=<key>
```
or set it as a cookie / custom header (depending on browser/client support).

**Event message format** (JSON lines):
```json
{
  "event":     "session.accepted",
  "timestamp": "2025-01-15T10:05:30.123Z",
  "data": {
    "session_id": "a1b2c3d4",
    "remote_addr": "203.0.113.42:51234"
  }
}
```

Common event types:

| Event | Description |
|-------|-------------|
| `session.accepted` | New client session established |
| `session.closed` | Session terminated |
| `stream.opened` | New mux stream opened within a session |
| `stream.closed` | Mux stream closed |
| `transport.connected` | Transport connected to upstream |
| `transport.disconnected` | Transport disconnected |
| `stats.snapshot` | Periodic stats push (every 5 s) |

To keep the connection alive send any text frame (e.g. `"ping"`) — the server ignores the content.

---

## Error responses

All error responses follow a consistent `ErrorResponse` schema:

```json
{
  "detail": "Invalid API key"
}
```

| HTTP Status | Meaning |
|-------------|---------|
| `400` | Bad request / validation error |
| `401` | Missing or invalid API key |
| `404` | Resource not found |
| `500` | Internal server error |

---

## Client examples

### cURL

```bash
# Health check (no auth)
curl http://127.0.0.1:8081/health

# Tunnel status
curl -H "X-API-Key: secret" http://127.0.0.1:8081/api/v1/status

# Stream logs (last 20 warning+)
curl -H "X-API-Key: secret" \
  "http://127.0.0.1:8081/api/v1/logs?n=20&level=warning"

# Graceful stop
curl -X POST -H "X-API-Key: secret" http://127.0.0.1:8081/api/v1/stop
```

### Python `httpx`

```python
import httpx

client = httpx.Client(
    base_url="http://127.0.0.1:8081",
    headers={"X-API-Key": "secret"},
)

status = client.get("/api/v1/status").json()
print(status["state"], status.get("uptime"))
```

### Umbra CLI (wraps the API)

```bash
umbra status      # calls GET /api/v1/status
umbra stop        # calls POST /api/v1/stop
umbra logs        # calls GET /api/v1/logs
```

---

## Configuring the API

Relevant `umbra.toml` settings:

```toml
[api]
# Address to listen on
listen = "127.0.0.1:8081"

# Required header value for all /api/v1/* endpoints (empty = no auth)
api_key = "change-me-in-production"

# CORS allowed origins (for the web dashboard)
cors_origins = ["http://localhost:3000"]

[metrics]
# Enable GET /metrics Prometheus endpoint
enabled = false
```

See [docs/configuration.md](configuration.md) for the full configuration reference.
