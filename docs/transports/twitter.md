# Twitter/X Transport (`twitter`)

The Twitter/X transport tunnels Umbra data through Direct Messages (DMs) using
**twikit**, an unofficial pure-HTTP async client that requires **no official API
keys**. Traffic appears as normal DM conversations between two accounts.

> **Requires:** Two Twitter/X accounts (one for client, one for server/relay).
> Session cookies are cached after first login — run the first time with credentials,
> then subsequent starts load cookies automatically.

## How It Works

```
Client                  Twitter/X HTTPS API               Server
──────                  ───────────────────               ──────
encode(data)  ──→   POST /i/api/1.1/dm/new2.json  ──→   poll DM history
base65536           (≤ 10 000 Unicode chars / DM)        decode(text)
                    rate: ~187 sends / 15 min
                    GET conversation/{id}.json   ←──   encode + send_dm
                    poll: ≤ 900 req / 15 min
                    (safe at 2 s interval)
```

Both sides exchange DMs in a 1-to-1 conversation using the peer's numeric user ID
as the conversation handle. Receive is **poll-based** — no DM push API exists on X.

## Key Constraints

| Constraint | Value |
|------------|-------|
| DM character limit | 10 000 Unicode chars |
| `base65536` density | ~2 bits/char → ~2 440 bytes binary per DM |
| Default `max_message_size` | 2 400 bytes (400-char safety margin) |
| Outbound rate window | ~187 sends / 15 min (~12.5/min) |
| Poll interval (recv) | 2 s (≈ 900 polls/15 min, within limit) |

## Address Format

The address passed to `connect()` must be the **numeric user ID** (string) of the
peer/relay account. You can find a user ID via:

```python
import asyncio, twikit
client = twikit.Client()
await client.login(auth_info_1="username", password="password")
user = await client.get_user_by_screen_name("relay_account_handle")
print(user.id)   # numeric ID string, e.g. "123456789"
```

## Configuration (`umbra.toml`)

```toml
[transport.twitter]
enabled          = false
username         = ""               # Twitter/X username (without @)
email            = ""               # Account email (second auth factor)
password         = ""               # Prefer UMBRA_TRANSPORT_TWITTER_PASSWORD env var
address          = ""               # Numeric user ID of the peer/relay account
                                    # (client: set to server's ID; server: leave empty)
session_dir      = "state/twitter/"
encoding         = "base65536"      # base65536 | base2048 | base64
rate_limit       = "12/minute"
poll_interval    = 2.0              # Seconds between DM history polls
max_message_size = 2400             # Bytes per DM payload
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `username` | `""` | Twitter/X username (without `@`) |
| `email` | `""` | Account email (second auth factor for login) |
| `password` | `""` | Account password. Prefer env var `UMBRA_TRANSPORT_TWITTER_PASSWORD` |
| `address` | `""` | Numeric user ID of the relay/peer account (client side required) |
| `session_dir` | `"state/twitter/"` | Directory for persisted session cookies |
| `encoding` | `"base65536"` | Binary encoding; `base65536` (default), `base2048`, or `base64` |
| `rate_limit` | `"12/minute"` | Outbound rate limiting to stay within Twitter limits |
| `poll_interval` | `2.0` | Seconds between DM history polls on the receive path |
| `max_message_size` | `2400` | Max binary bytes per DM (base65536 overhead included) |
| `recv_timeout` | `300.0` | Seconds before `recv()` times out |

## Encodings

| Encoding | Approx bytes/DM | Notes |
|----------|-----------------|-------|
| `base65536` | ~2 440 | 2 bits/char — highest throughput, non-ASCII glyphs |
| `base2048` | ~1 365 | 1 bit/char — emoji-like characters |
| `base64` | ~730 | ASCII-safe, lowest throughput |

Prefer `base65536` for throughput. Use `base64` if the account is heavily monitored
and non-ASCII DMs are suspicious.

## Session Management

On the first run Umbra logs in interactively using `username` + `password` + `email`.
After a successful login the session cookies are saved to `<session_dir>/cookies.json`.
On subsequent starts the cookies are loaded directly, skipping the password exchange.

```
state/twitter/
└── cookies.json   ← auto-created on first login
```

> **Security:** Keep `session_dir` private. Anyone with `cookies.json` can
> post as your account.

## Dev Setup

```bash
# 1. Fill in credentials (server side)
uv run umbra dev setup   # prompts for UMBRA_DEV_TWITTER_SERVER_* env vars
#  — or manually edit config/dev-server.toml [transport.twitter]

# 2. Fill in credentials (client side)
uv run umbra dev setup
#  — or manually edit config/dev-client.toml [transport.twitter]

# 3. Enable the transport in both configs
# set enabled = true in [transport.twitter]

# 4. Note the server's numeric user ID (printed by umbra dev setup)
# and set address = "<server_user_id>" in the client config
```

## Limitations

| Feature | Support |
|---------|---------|
| Works without official API | ✅ (twikit uses unofficial endpoints) |
| DM push delivery | ❌ (poll-based only; latency = poll_interval) |
| Throughput | Low (~2 440 B/poll cycle) |
| Censorship resistance | ✅ (Twitter/X rarely blocked wholesale) |
| Detection resistance | Medium (high DM frequency is detectable) |
| Requires accounts | ✅ (2 accounts needed) |
| Ban risk | Medium-High (TOS violation; cookie reuse reduces risk) |

## When to Use

Use the Twitter/X transport when:
- Social platforms are accessible but raw TCP/TLS and WebRTC are blocked
- You cannot set up a Baileys Node.js bridge for WhatsApp
- Low-to-medium latency is acceptable (>2 s baseline from polling)

For higher throughput, prefer `whatsapp` with `file_attachment` encoding.
