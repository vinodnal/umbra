# Raw TCP Transport (`raw-tcp`)

The TCP transport provides a direct, unencrypted TCP connection. It is the simplest
possible transport and is used for local development, intranet scenarios, or when
wrapped by an external VPN or stunnel.

> **Not recommended for production:** TCP traffic is trivially identifiable by DPI
> firewalls. Use the TLS transport or a social media transport in censored environments.

## Address Format

```
host:port
```

Examples:
- `127.0.0.1:9000`
- `relay.example.com:9000`
- `[::1]:9000` (IPv6)

## Configuration (`umbra.toml`)

```toml
[transport.raw-tcp]
address = "relay.example.com:9001"
```

No additional parameters are required.

## Usage

### Client — direct connection

```python
from umbra.transport.raw.tcp import TcpTransport

transport = TcpTransport()
await transport.connect("relay.example.com:9001")
await transport.send(b"hello")
data = await transport.recv()
await transport.close()
```

### Server — listening

```python
from umbra.transport.raw.tcp import TcpTransport

tcp = TcpTransport()
listener = await tcp.listen("0.0.0.0:9001")

async def handle(client):
    data = await client.recv()
    await client.send(b"echo: " + data)
    await client.close()

await listener.serve(handle)
```

## Protocol Details

- Uses `anyio.connect_tcp` / `anyio.create_tcp_listener` internally.
- Data is sent and received as raw byte streams.
- The transport layer above Umbra adds encryption (Noise IK) and framing.

## Limitations

| Feature | Support |
|---------|---------|
| DPI evasion | ❌ None |
| IPv4 | ✅ |
| IPv6 | ✅ |
| Multiple connections | ✅ (yamux mux above) |

## When to Use

- Local testing and development
- Trusted private networks (LAN, VPN)
- As a baseline for debugging the Umbra protocol stack
