# DNS Transport (`dns`)

The DNS transport encodes Umbra data into DNS subdomain queries and reads responses
as TXT records, tunneling data through a recursive resolver. This allows Umbra to
operate in environments where only UDP port 53 traffic is permitted (captive portals,
hotel Wi-Fi, some corporate networks).

## How It Works

```
Client app
  │
  ├─ UPSTREAM: data segments encoded as subdomains
  │    e.g. ABCDEFGH01234567.session-id.tunnel.example.com A?
  │
  └─ DOWNSTREAM: server replies with TXT records containing encoded data
       e.g. TXT "ABCDEFGH01234567..."
```

1. The client connects by sending a special `HELO` query.
2. Payload bytes are base32hex-encoded (RFC 4648 §7) and split into 35-byte chunks,
   each fitting within one DNS label (≤ 63 characters).
3. The server responds with TXT records containing encoded downstream data.
4. The client polls periodically for new responses.

## Address Format

The address is the **tunnel domain** (the zone your authoritative server controls):

```
tunnel.example.com
```

## Configuration (`umbra.toml`)

```toml
[transport.dns]
domain        = "tunnel.example.com"
resolver      = "8.8.8.8"        # DNS resolver IP
port          = 53                # Resolver port
poll_interval = 0.2               # Seconds between downstream polls
connect_timeout  = 10.0
session_timeout  = 300.0
max_retries      = 3
```

### Server-side config

```toml
[server.dns]
domain      = "tunnel.example.com"
listen      = "0.0.0.0:5053"     # UDP listener (port 53 needs root/CAP_NET_BIND_SERVICE)
max_sessions = 256
session_ttl  = 300.0
downstream_ttl = 0                # TTL for TXT records (0 = no caching)
```

## DNS Delegation Setup

Delegate the tunnel subdomain to your server's IP:

```dns
; In example.com zone
tunnel    NS  ns1.example.com.
ns1       A   203.0.113.42      ; Your server IP
```

Alternatively, use a glue record if `ns1` is under `example.com`.

## Encoding Details

| Parameter | Value |
|-----------|-------|
| Alphabet | Base32hex (RFC 4648 §7), lowercase a–v, 0–9 |
| Max bytes per label | 35 bytes → 56 base32hex chars |
| Max DNS name length | 253 characters (multiple labels per query) |
| Padding | None (base32hex output is always ≤ 63 chars per segment) |

## Performance Characteristics

DNS tunneling is **slow** due to:
- Round-trip latency per poll cycle
- Low bandwidth (≤ ~1–3 KB/s typically)
- Resolver caching (mitigated by unique subdomains + TTL 0)

| Scenario | Typical throughput |
|----------|-------------------|
| Direct UDP to server | ~3–5 KB/s |
| Through public resolver | ~0.5–1.5 KB/s |

DNS tunneling is best suited for initial bootstrap or low-bandwidth control traffic,
not for high-throughput streaming.

## Usage

```python
from umbra.transport.dns.transport import DnsTransport

transport = DnsTransport()
await transport.connect("tunnel.example.com")
await transport.send(b"data")
data = await transport.recv()
await transport.close()
```

## Limitations

| Feature | Support |
|---------|---------|
| Works in captive portals | ✅ (if DNS is allowed) |
| Throughput | Low (~1–3 KB/s) |
| Latency | High (each poll = one DNS round-trip) |
| Firewall evasion | ✅ (DNS is rarely blocked) |
| DNSSEC | Not implemented |

## When to Use

Use the DNS transport as a **last resort** when all other transports are blocked.
It is reliable even in hotel/airport Wi-Fi captive portals and heavily filtered
corporate environments.
