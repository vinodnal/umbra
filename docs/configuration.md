# Configuration Reference

Umbra is configured via a TOML file named `umbra.toml` in the working directory.
Generate a starting template with:

```bash
umbra config init
```

Validate your configuration with:

```bash
umbra config validate
```

## Loading Priority

Configuration values are applied in this order (highest wins):

1. **Environment variables** — `UMBRA_<SECTION>_<KEY>=value`
2. **`umbra.toml`** — TOML config file
3. **Built-in defaults** — sensible defaults for all options

## Environment Variable Format

Nested keys use double-underscore (`__`) to separate levels:

```bash
UMBRA_GENERAL_LOG__LEVEL=debug
UMBRA_CLIENT_SOCKS_LISTEN=127.0.0.1:1090
UMBRA_API_API_KEY=my-secret-key
```

---

## `[general]` — Global Settings

```toml
[general]
mode        = "client"          # "client" | "server" | "bridge"
private_key = "keys/umbra.key"  # Path to this node's Ed25519/X25519 private key

[general.log]
level  = "info"    # "trace" | "debug" | "info" | "warn" | "error"
format = "console" # "console" (human) | "json" (structured)
file   = ""        # Write logs to file (empty = stdout only)
```

| Key | Default | Description |
|-----|---------|-------------|
| `mode` | `"client"` | Operating mode: `client`, `server`, or `bridge` |
| `private_key` | `"keys/umbra.key"` | Path to the Ed25519 private key file |
| `log.level` | `"info"` | Minimum log level: `trace`, `debug`, `info`, `warn`, `error` |
| `log.format` | `"console"` | Log output format |
| `log.file` | `null` | Optional log file path |

---

## `[client]` — Client Settings

```toml
[client]
server_public_key      = "keys/server.pub"   # Path to server's public key
socks_listen           = "127.0.0.1:1080"    # SOCKS5 proxy listen address
http_listen            = "127.0.0.1:8080"    # HTTP CONNECT proxy (null to disable)
strategy               = "failover"          # Transport selection strategy
reconnect_max_backoff  = 60                  # Max reconnect delay in seconds
reconnect_base_delay   = 1.0                 # Initial reconnect delay in seconds
```

| Key | Default | Description |
|-----|---------|-------------|
| `server_public_key` | `""` | Path to server's public key (required) |
| `socks_listen` | `"127.0.0.1:1080"` | SOCKS5 proxy bind address |
| `http_listen` | `"127.0.0.1:8080"` | HTTP CONNECT proxy bind address (`null` to disable) |
| `strategy` | `"failover"` | Multi-transport strategy: `failover`, `round-robin`, `lowest-latency` |
| `reconnect_max_backoff` | `60` | Maximum retry delay (seconds) |
| `reconnect_base_delay` | `1.0` | Base retry delay (seconds) |

### Transport strategies

| Strategy | Behaviour |
|----------|-----------|
| `failover` | Try transports in priority order; switch on failure |
| `round-robin` | Cycle through transports in order |
| `lowest-latency` | Pick the transport with the lowest measured RTT |

---

## `[server]` — Server Settings

```toml
[server]
listen                = "0.0.0.0:9000"                 # Bind address for tunnel connections
allowed_keys_dir      = "keys/allowed/"                 # Directory of permitted client public keys
max_sessions          = 100                             # Maximum concurrent client sessions
max_stream_bandwidth  = 0                               # Per-stream bandwidth cap (bytes/s; 0 = unlimited)
dns_resolver          = "https://1.1.1.1/dns-query"    # DoH resolver for server-side DNS lookups
```

| Key | Default | Description |
|-----|---------|-------------|
| `listen` | `"0.0.0.0:9000"` | TCP listen address |
| `allowed_keys_dir` | `"keys/allowed/"` | Directory of allowlisted client `.pub` files |
| `max_sessions` | `100` | Maximum simultaneous sessions |
| `max_stream_bandwidth` | `0` | Per-stream bandwidth cap in bytes/sec (`0` = no limit) |
| `dns_resolver` | `"https://1.1.1.1/dns-query"` | DNS-over-HTTPS resolver URL for server-side lookups |

### Client allowlist

Place Base64-encoded client public keys as `.pub` files in `allowed_keys_dir`.
Files are named by key fingerprint:

```
keys/allowed/
├── a1b2c3d4e5f67890.pub
└── fedcba9876543210.pub
```

Generate a new key pair and display the public key fingerprint:

```bash
umbra keys generate --output keys/
umbra keys show
```

---

## `[api]` — REST API & WebSocket Server

```toml
[api]
enabled      = true
listen       = "127.0.0.1:8081"
api_key      = ""                          # Empty = no auth (dev only)
cors_origins = ["http://localhost:3000"]   # Allowed CORS origins
```

| Key | Default | Description |
|-----|---------|-------------|
| `enabled` | `true` | Enable the management API |
| `listen` | `"127.0.0.1:8081"` | API server bind address |
| `api_key` | `""` | Bearer token required for API calls (set via `UMBRA_API_API_KEY`) |
| `cors_origins` | `["http://localhost:3000"]` | Allowed CORS origins for the web dashboard |

> **Security note:** Always set `api_key` in production. Never expose the API port
> to the public internet without authentication.

---

## `[metrics]` — Prometheus Metrics

```toml
[metrics]
enabled = true
listen  = "127.0.0.1:9100"
```

Exposes a `/metrics` endpoint compatible with Prometheus scraping.

---

## Transport Configuration

Each transport section lives under `[transport.<name>]`.

The `enabled` key controls whether a transport is active.  You can toggle it:

- **Directly** — edit `umbra.toml`, then restart or send a SIGHUP to the daemon.
- **Via CLI** — `umbra transports enable <name>` / `umbra transports disable <name>` (edits the file for you).
- **Via REST API** — `POST /api/v1/transports/<name>/enable` or `/disable` (takes effect on next reload).
- **Via web dashboard** — use the Enable / Disable toggle on the Transports page; the dashboard calls the REST API.

Individual transport config keys can be updated without hand-editing TOML:

```bash
# CLI — writes directly to the config file
umbra transports configure raw-tcp listen=0.0.0.0:9001

# REST API — via running daemon
curl -X PUT http://127.0.0.1:8081/api/v1/transports/raw-tcp/config \
  -H "X-API-Key: secret" \
  -H "Content-Type: application/json" \
  -d '{"config": {"listen": "0.0.0.0:9001"}}'
```

The full config file can also be replaced in one request:

```bash
curl -X PUT http://127.0.0.1:8081/api/v1/config \
  -H "X-API-Key: secret" \
  -H "Content-Type: application/json" \
  -d '{"config_toml": "[server]\nlisten = \"0.0.0.0:9000\"\n"}'
```

### `[transport.raw-tcp]`

```toml
[transport.raw-tcp]
enabled = true
address = "relay.example.com:9001"
```

### `[transport.raw-tls]`

```toml
[transport.raw-tls]
enabled    = true
address    = "relay.example.com:443"
sni        = "cdn.example.com"    # SNI override (domain fronting); default = host
alpn       = ["h2", "http/1.1"]   # TLS ALPN negotiation list
ca_cert    = null                 # Custom CA bundle path (null = system default)
verify     = true                 # TLS certificate verification
```

### `[transport.raw-ws]`

```toml
[transport.raw-ws]
enabled = true
address = "wss://relay.example.com/umbra"

[transport.raw-ws.headers]
"Host" = "cdn.example.com"    # Override Host header (domain fronting)
```

### `[transport.whatsapp]`

```toml
[transport.whatsapp]
enabled          = true
phone            = "+1234567890"             # Server-side WhatsApp account
session_dir      = "state/whatsapp/"
encoding         = "base65536"              # base65536 | base2048 | base64 | file_attachment
rate_limit       = "6/minute"               # Token bucket rate
max_message_size = 60000                    # Bytes per WhatsApp message
bridge_node_path = "node"                   # Path to Node.js binary
bridge_script    = "packages/umbra-transport-social/bridge/whatsapp/dist/bridge.js"
```

> **Credentials:** Set `UMBRA_TRANSPORT_WHATSAPP_PASSWORD` (if applicable) via
> environment variables, never in the config file.

### `[transport.messenger]`

```toml
[transport.messenger]
enabled     = true
username    = "your_fb_email@example.com"
session_dir = "state/messenger/"
encoding    = "base65536"
rate_limit  = "15/minute"
```

### `[transport.instagram]`

```toml
[transport.instagram]
enabled     = true
username    = "your_ig_handle"
session_dir = "state/instagram/"
encoding    = "base65536"
rate_limit  = "3/minute"
```

### `[transport.dns]`

```toml
[transport.dns]
enabled       = true
domain        = "tunnel.example.com"
resolver      = "8.8.8.8"     # Upstream DNS resolver IP (no port)
poll_interval = 200            # Milliseconds between downstream polls (integer)
dns_listen    = "0.0.0.0:53"  # Server only: UDP listen address
```

### `[transport.twitter]`

```toml
[transport.twitter]
enabled          = false
username         = ""               # Twitter/X username (without @)
email            = ""               # Account email (second auth factor)
password         = ""               # Prefer UMBRA_TRANSPORT_TWITTER_PASSWORD env var
address          = ""               # Numeric user ID of the peer/relay account
session_dir      = "state/twitter/"
encoding         = "base65536"      # base65536 | base2048 | base64
rate_limit       = "12/minute"
poll_interval    = 2.0              # Seconds between DM history polls
max_message_size = 2400             # Bytes per DM payload
```

See [docs/transports/twitter.md](transports/twitter.md) for full details.

### `[transport.webrtc]`

```toml
[transport.webrtc]
enabled        = true
signaling_url  = "https://signal.example.com/api/v1/signal"
stun_servers   = ["stun:stun.l.google.com:19302"]
turn_servers   = []   # Optional TURN server configs
```

---

## Complete Example

See [`umbra.toml.example`](../umbra.toml.example) for a fully annotated example
that covers all options.

---

## Security Recommendations

1. **Never commit `umbra.toml` to version control** — it may contain API keys or
   session directories. Add `umbra.toml` to `.gitignore`.
2. **Use environment variables for secrets** — `api_key`, passwords, and bearer
   tokens should come from environment variables, not the config file.
3. **Restrict API port** — bind the API to `127.0.0.1` and use the web dashboard
   over an SSH tunnel or VPN in production.
4. **Enable `allowed_keys_dir`** — without an allowlist, any client with the correct
   Noise IK key can connect to your server.
5. **Rotate keys periodically** — run `umbra keys generate` to create new key pairs
   and distribute the new public key before decommissioning the old one.
