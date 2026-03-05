# TLS Transport (`raw-tls`)

The TLS transport wraps TCP in TLS 1.3, making Umbra traffic appear as standard
HTTPS connections. It supports **SNI spoofing** (domain fronting) and custom ALPN
negotiation for maximum camouflage.

## Address Format

```
host:port
```

Examples:
- `cdn.cloudflare.com:443`
- `relay.example.com:8443`

## Configuration (`umbra.toml`)

```toml
[transport.raw-tls]
address    = "cdn.cloudflare.com:443"
sni        = "allowed-cdn.example.com"   # Override SNI (domain fronting)
alpn       = ["h2", "http/1.1"]           # ALPN protocols
ca_cert    = "/etc/umbra/ca.pem"          # Custom CA bundle (optional)
verify     = true                         # Disable only for testing
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `sni` | same as host | TLS SNI hostname override (domain fronting) |
| `alpn` | `["h2", "http/1.1"]` | ALPN negotiation list |
| `ca_cert` | system store | Path to PEM CA certificate bundle |
| `verify` | `true` | Enable TLS certificate verification |

## Domain Fronting

Domain fronting sends the real destination in the encrypted SNI field while sending
a CDN-hosted domain in the unencrypted proxy connect, or vice versa. Umbra supports
this via the `sni` kwarg:

```python
await transport.connect(
    "real-server.backend.internal:443",
    sni="cdn-front.example.com",  # What the firewall sees
)
```

> Note: Many CDN providers have restricted domain fronting. Check your CDN's ToS.

## Usage

```python
from umbra.transport.raw.tls import TlsTransport

transport = TlsTransport()
await transport.connect(
    "relay.example.com:443",
    sni="cdn.example.com",     # Domain fronting
    alpn=["h2"],
)
await transport.send(b"data")
data = await transport.recv()
await transport.close()
```

## TLS Certificate for Server

When running an Umbra server with TLS, obtain a certificate from Let's Encrypt
or use a self-signed cert with a custom CA bundle:

```bash
certbot certonly --standalone -d relay.example.com
```

Point the server at the certificate directory via the server config.

## Protocol Details

- TLS 1.3 only (anyio enforces modern defaults)
- Server certificate verification enabled by default
- SNI hostname is set independently from the TCP destination

## Limitations

| Feature | Support |
|---------|---------|
| DPI evasion | ✅ Looks like HTTPS |
| Domain fronting | ✅ via `sni` |
| IPv4 / IPv6 | ✅ |
| ALPN customization | ✅ |

## When to Use

This is the **recommended baseline transport** for production. TLS traffic is
ubiquitous and difficult to block without collateral damage. Combine with SNI
spoofing for censored networks.
