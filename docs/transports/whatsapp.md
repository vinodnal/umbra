# WhatsApp Transport (`whatsapp`)

The WhatsApp transport covertly channels Umbra data through WhatsApp messages using
the **Baileys** TypeScript library via a Node.js subprocess bridge. Traffic appears
as normal personal WhatsApp conversations.

> **Requires:** Two WhatsApp accounts (one for client, one for server). QR-code
> authentication session is cached after first scan.

## Architecture

```
Python (Umbra) ←──── JSON-RPC stdin/stdout ────► Node.js (Baileys bridge)
                                                        │
                                                        └── WhatsApp Web API
```

The Python client communicates with a Node.js subprocess through a line-delimited
JSON-RPC protocol. The bridge handles WhatsApp Web socket management.

## Configuration (`umbra.toml`)

```toml
[transport.whatsapp]
phone_number    = "+1234567890"         # Destination WhatsApp number
encoding        = "base65536"           # How to encode binary data
rate_limit      = "12/minute"           # Token bucket rate (msgs/unit)
session_dir     = "~/.umbra/whatsapp"   # QR session cache directory
bridge_timeout  = 30.0                  # Seconds to wait for bridge ready
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `encoding` | `"base65536"` | `"base65536"`, `"base2048"`, `"base64"`, or `"file_attachment"` |
| `rate_limit` | `"12/minute"` | Messages per time unit (avoid spam detection) |
| `session_dir` | `~/.umbra/whatsapp` | Directory for QR auth session cache |
| `bridge_timeout` | `30.0` | Node.js bridge startup timeout |

## Encodings

| Encoding | Bytes/message | Notes |
|----------|---------------|-------|
| `base65536` | ~2730 | Looks like garbled text; high ratio |
| `base2048` | ~1365 | Emoji-like characters |
| `base64` | ~1365 | Standard ASCII; recognisable to humans |
| `file_attachment` | ~64 KB | Embed data in a `.bin` attachment |

Prefer `base65536` or `file_attachment` to maximise throughput and minimise
detectable patterns.

## First-Run Authentication

On the first run, the Baileys bridge prints a QR code to the terminal. Scan it with
the WhatsApp client (Settings → Linked Devices). The session is saved to `session_dir`
and reused automatically on subsequent runs.

```
umbra client start --transport whatsapp
# QR code will appear — scan with phone
```

## Rate Limiting

WhatsApp rate-limits messages and may flag accounts for automated use. The built-in
token bucket enforces the configured `rate_limit`. Default `12/minute` (once every 5
seconds) is safe for most use cases.

Do **not** set limits above `60/minute` without testing — accounts can be banned.

## Limitations

| Feature | Support |
|---------|---------|
| End-to-end encryption | ✅ (WhatsApp E2E) |
| Censorship resistance | ✅ (WhatsApp rarely blocked wholesale) |
| Detection resistance | ✅ (looks like normal chat) |
| Throughput | Low (~2–5 KB/s effective) |
| Requires accounts | ✅ (2 accounts needed) |
| Automated ban risk | Medium |

## Node.js Dependency

The bridge requires Node.js ≥ 20 and the dependencies listed in
`packages/umbra-transport-social/bridge/whatsapp/package.json`:

```bash
cd packages/umbra-transport-social/bridge/whatsapp
npm install
```

The Umbra build process runs this automatically when packaging.

## When to Use

Use the WhatsApp transport when:
- Raw TCP/TLS is blocked and social platforms are accessible
- High-bandwidth is not required (control channel, low-latency chat)
- You have two WhatsApp accounts available for tunnel endpoints
